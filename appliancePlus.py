import os
import json
import re
from datetime import datetime, timezone
import threading
import asyncio
from mididings import *
from mididings.event import CtrlEvent, ProgramEvent, SysExEvent
from mididings import run as mididings_run
import mididings.engine as engine
from nicegui import app, ui, run
import subprocess

# --- Global Configuration ---
# Midi Device Status
#TARGET_PORTS = ["PODxt", "rtpmidi", "Fastlane", "Pico", "H4MIDI-WC"]
TARGET_PORTS = ["rtpmidi", "PODxt",  "Pico", "H4MIDI-WC",] # MIDI Device Status - Define all the MIDI ports you want to track

# Mididings Scene Names
SCENE_1_TEXT = 'Scene 1: PODxt-DIN, Pod-UI-rtp' # PODxt and UI only
SCENE_2_TEXT = 'Scene 2: PODxt-USB, Midi Captain-USB, Pod-UI-rtp' # PODxt & MC via usb Note: PODxt echoes CC & PC messages on USB
SCENE_3_TEXT = 'Scene 3: PODxt-DIN, Midi Captain-DIN, Pod-UI-rtp' # PODxt & MC via DIN
SCENE_4_TEXT = 'Scene 4: Restart NiceGUI'

# Mididings config
config(
    backend='alsa', 
    client_name = 'appliance',
    initial_scene = 3,
    in_ports=['in1-UI', 'in2pod', 'in3mc' ],
    out_ports = [ 'out1ui', 'out2pod', 'out3mc' ]
)

# Midi Captain Page Contol
#MC_PAGE_COLOURS = ['red', 'orange', 'yellow', 'green', 'blue', 'purple', 'cyan', 'white']
#MC_PAGE_NAMES = [('Set 1', 'red'), ('Set 2', 'orange'), ('Set 3', 'yellow'), ('Set 4', 'green'), ('Set 5', 'blue'), ('Set 6', 'magenta')]
MC_PAGE_NAMES = [('Set 1', 'red'), ('Set 2', 'orange'), ('Set 3', 'yellow'), ('Set 4', 'green'), ('Set 5', 'blue'), ('Set 6', 'magenta'), ('Set 7', 'cyan'), ('Set 8', 'white'),]
MC_COLUMN_NO = 4
MC_PAGE_PREFIX = 'Set'
MC_PAGE_JUMP_CC = 120

# PODxt Patch Archive & Resore
ARCHIVE_DIR = "podxt_archive"  # Subdirectory in same directory as the appliance.py 

# ALSA midi routing
# PODxt via DIN to Pod-UI via rtpmidi
def route_1():
    
    subprocess.run(['aconnect', '-x']) # 1. Disconnect all existing connections
    
    subprocess.run(['aconnect', 'rtpmidid:2', 'H4MIDI-WC:1']) # 2. Connect rtpmidid to PODxt DIN
    
    subprocess.run(['aconnect', 'H4MIDI-WC:1', 'rtpmidid:2']) # 3. Connect PODxt DIN back to rtpmidid

# PODxt and Midi Captain via USB Pod-UI via rtpmidi
def route_2():
    
    subprocess.run(['aconnect', '-x']) # 1. Disconnect all existing connections
            
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0']) # 2. Connect Ui via rtpmidi to mididings
    
    subprocess.run(['aconnect', 'PODxt:0', 'appliance:1']) # 3. Connect PODxt USB to mididings

    subprocess.run(['aconnect', 'Pico:0', 'appliance:2']) # 4. Connect MidiCaptain USB to mididings

    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2']) # 5. Connect mididings to UI via rtp
   
    subprocess.run(['aconnect', 'appliance:4', 'PODxt:0'])  # 6. Connect mididings to PODxt USB
    
    subprocess.run(['aconnect', 'appliance:5', 'Pico:0']) # 7. Connect mididings to Midi Captain USB

# PODxt DIN, Midi Captain DIN and Pod-UI via rtpmidi
def route_3():
    
    subprocess.run(['aconnect', '-x'])  # 1. Disconnect all existing connections
    
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0']) # 2. Connect Ui via rtpmidi to mididings

    subprocess.run(['aconnect', 'H4MIDI-WC:1', 'appliance:1']) # 3. Connect Ui PODxt DIN to mididings
            
    subprocess.run(['aconnect', 'H4MIDI-WC:0', 'appliance:2']) # 4. Connect MidiCaptain DIN to mididings
    
    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2']) # 5. Connect mididings to UI via rtp
    
    subprocess.run(['aconnect', 'appliance:4', 'H4MIDI-WC:1']) # 6. Connect mididings to PODxt DIN
    
    subprocess.run(['aconnect', 'appliance:5', 'H4MIDI-WC:0']) # 7. Connect mididings to Midi Captain DIN


# MIDI Device Status 
# State dictionary tracks the status of each individual port
state = {
    "ports_status": {port: False for port in TARGET_PORTS},
    "available_ports": []
}

def get_alsa_midi_ports():
    """Runs aconnect -l and returns the raw output string."""
    try:
        # Executes the native ALSA command safely, returning the terminal text
        return subprocess.check_output(["aconnect", "-l"], text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""

async def midi_port_watcher():
    """Background loop that periodically checks for multiple MIDI ports via ALSA's aconnect."""
    while True:
        try:
            # Capture the output from the Linux shell on a worker thread
            raw_output = await run.io_bound(get_alsa_midi_ports)
            state["available_ports"] = [raw_output]  # Stores raw logs for debugging if needed
            
            # Check status for every target port independently against the output string
            for target in TARGET_PORTS:
                found = target.lower() in raw_output.lower()
                
                # Only update if the status changed to prevent UI flicker
                if state["ports_status"][target] != found:
                    state["ports_status"][target] = found
                    
        except Exception as e:
            print(f"Error scanning MIDI ports: {e}")
            # Reset all to False on total failure
            for target in TARGET_PORTS:
                state["ports_status"][target] = False
                
        await asyncio.sleep(2)
# MIDI Device Status.. Ends

## PODxt Patch extraction & Decoding from https://github.com/arteme/pod-ui/issues/83
# CC numbers to extract from the patch dump and re-send as CC events
CC_LIST = [
    26, # compressor
    25, # stomp
    50, # mod
    28, # delay
    22, # noise gate
    63, # eq
    36, # reverb
    43, # wah
]

# MIDI channel to use for the emitted CC events to
OUTPUT_CHANNEL = 1

# Header bytes common to all PODxt patch dump messages (everything before
# the device id / 160 data bytes). SysExFilter() accepts a partial prefix
# match as long as it doesn't include the trailing F7.
PODXT_DUMP_HEADER = [0xf0, 0x00, 0x01, 0x0c, 0x03, 0x74]

DATA_OFFSET = 7
ADDR_OFFSET = 32

def extract_ccs(ev):
    """
    Given a PODxt patch-dump SysEx MidiEvent, pull out the byte for each
    CC number in CC_LIST and emit it as a regular CtrlEvent.
    """
    data = ev.sysex  # full sysex message, including leading F0 / trailing F7

    events = []
    for cc in CC_LIST:
        byte_index = DATA_OFFSET + cc + ADDR_OFFSET

        if byte_index >= len(data):
            # Message too short / CC out of range for this data block -
            # skip rather than raising, in case of malformed input.
            continue

        value = data[byte_index] & 0x7f  # keep it a valid 7-bit CC value
        #print(f"CC {cc} = {value}")
        
        events.append(CtrlEvent(ev.port, OUTPUT_CHANNEL, cc, value))
    print('extracting CCs')
    return events


# Give Program Change time work before send a "get edit buffer" sysex message 
def send_delayed_sysex(ev, delay=0.1):
    sysex = SysExEvent(2, [0xf0, 0x00, 0x01, 0x0c, 0x03, 0x75, 0xf7])
    threading.Timer(delay, engine.output_event, args=[sysex]).start()


ARCHIVE_DIR = "podxt_archive"
os.makedirs(ARCHIVE_DIR, exist_ok=True)

# Thread-safe buffer updated ONLY when manual_capture_armed is True
syx_archive_state = {
    "manual_capture_armed": False,
    "latest_bytes": None,
    "detected_name": "",
    "last_updated": "None yet",
    "lock": threading.Lock(),
}

def extract_podxt_patch_name(raw: bytes) -> str:
    """
    Extracts the 16-character ASCII patch name from a PODxt 0x74 dump.
    In PODxt SysEx (F0 00 01 0C 03 74 <sub/ver> <160 data bytes> F7),
    DATA_OFFSET = 7 starts the 160-byte buffer where bytes 0..15 hold the name.
    """
    if len(raw) >= DATA_OFFSET + 16:
        candidate = raw[DATA_OFFSET : DATA_OFFSET + 16]
        if all(0x20 <= b <= 0x7E for b in candidate):
            name = candidate.decode("ascii").strip()
            if name:
                return name

    # Fallback: scan payload for the first 16-byte printable ASCII block
    payload = raw[6:-1]
    for i in range(len(payload) - 15):
        chunk = payload[i : i + 16]
        if all(0x20 <= b <= 0x7E for b in chunk):
            name = chunk.decode("ascii").strip()
            if len(name) >= 2:
                return name

    return ""

def capture_manual_syx(ev):
    """
    Non-blocking mididings Call() handler.
    Ignores routine Program Change dumps unless manual capture was explicitly requested.
    """
    raw = bytes(ev.sysex)
    if len(raw) < 150:
        return

    with syx_archive_state["lock"]:
        if not syx_archive_state["manual_capture_armed"]:
            return
        syx_archive_state["manual_capture_armed"] = False
        syx_archive_state["latest_bytes"] = raw
        syx_archive_state["detected_name"] = extract_podxt_patch_name(raw)
        syx_archive_state["last_updated"] = datetime.now().strftime("%H:%M:%S")

def trigger_manual_podxt_capture():
    """Arms manual capture and asks PODxt (Port 2) to send its current Edit Buffer."""
    with syx_archive_state["lock"]:
        syx_archive_state["manual_capture_armed"] = True
    sysex = SysExEvent(2, [0xf0, 0x00, 0x01, 0x0c, 0x03, 0x75, 0xf7])
    engine.output_event(sysex)

def list_archived_patches():
    """Returns sorted metadata dicts for all archived patches."""
    patches = []
    for fname in sorted(os.listdir(ARCHIVE_DIR)):
        if fname.endswith(".json"):
            try:
                with open(os.path.join(ARCHIVE_DIR, fname), "r", encoding="utf-8") as f:
                    patches.append(json.load(f))
            except Exception as e:
                print(f"Error reading {fname}: {e}")
    return patches

def save_current_patch(name: str, description: str, packs: str) -> tuple[bool, str]:
    """Saves the manually captured .syx dump and JSON metadata to disk."""
    with syx_archive_state["lock"]:
        raw = syx_archive_state["latest_bytes"]

    if not raw:
        return False, "No manual capture buffered yet. Click 'Capture Current Tone' first."

    clean_name = name.strip() or datetime.now().strftime("Patch_%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", clean_name).strip("_")

    syx_filename = f"{slug}.syx"
    syx_path = os.path.join(ARCHIVE_DIR, syx_filename)
    meta_path = os.path.join(ARCHIVE_DIR, f"{slug}.json")

    with open(syx_path, "wb") as f:
        f.write(raw)

    meta = {
        "slug": slug,
        "name": clean_name,
        "syx_file": syx_filename,
        "bytes": len(raw),
        "description": description.strip(),
        "model_packs": packs.strip(),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return True, f"Saved '{clean_name}' ({len(raw)} bytes)"

def update_patch_metadata(slug: str, new_description: str, new_packs: str) -> tuple[bool, str]:
    """Updates the description and model packs in an existing patch's JSON file."""
    meta_path = os.path.join(ARCHIVE_DIR, f"{slug}.json")
    if not os.path.exists(meta_path):
        return False, f"Metadata file missing for {slug}"

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    meta["description"] = new_description.strip()
    meta["model_packs"] = new_packs.strip()
    meta["updated_at"] = datetime.now(timezone.utc).isoformat()

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    return True, f"Updated description for '{meta.get('name', slug)}'"

def restore_archived_patch(syx_filename: str) -> tuple[bool, str]:
    """Sends an archived .syx file back to PODxt on output port 2."""
    syx_path = os.path.join(ARCHIVE_DIR, syx_filename)
    if not os.path.exists(syx_path):
        return False, f"File missing: {syx_filename}"

    with open(syx_path, "rb") as f:
        raw = f.read()

    if not (raw.startswith(b"\xf0") and raw.endswith(b"\xf7")):
        return False, "Invalid SysEx framing (missing F0/F7)"

    engine.output_event(SysExEvent(2, list(raw)))
    return True, f"Sent {syx_filename} ({len(raw)} bytes) to PODxt"

def delete_archived_patch(slug: str) -> tuple[bool, str]:
    """Deletes both the .syx binary dump and its .json metadata file from disk."""
    syx_path = os.path.join(ARCHIVE_DIR, f"{slug}.syx")
    meta_path = os.path.join(ARCHIVE_DIR, f"{slug}.json")

    removed = False
    for path in (syx_path, meta_path):
        if os.path.exists(path):
            os.remove(path)
            removed = True

    if not removed:
        return False, f"Files not found for '{slug}'"
    return True, f"Deleted '{slug}' from archive"


## PODxt Patch extraction & Decoding.. Ends

# Shared state updated by both UI clicks and mididings Call()
midi_state = {'current_page': 0}

def handle_page_jump(val):
    # Prevent feedback loops if mididings echoes the event back
    if midi_state['current_page'] == val:
        return
        
    midi_state['current_page'] = val
        
    ev = CtrlEvent(3, OUTPUT_CHANNEL, MC_PAGE_JUMP_CC, val) # ( op port 3 out3mc, midi channel 1, Page change CC 120, val is page number)
    engine.output_event(ev)
    send_delayed_sysex(ev)

# Mididings Scene Control Button Colours
sc_buttons = {}

def select_scene(scene_num: int):
    engine.switch_scene(scene_num)
    for num, btn in sc_buttons.items():
        btn.props(f'color={"green" if num == scene_num else "grey"}')


# Mididings
# 1. Define mididings Scenes
scenes_config = {
    1: Scene(SCENE_1_TEXT, [Init(Call(route_1)), # PODxt DIN and UI only
                           ]
            ),
        2: Scene(SCENE_2_TEXT, [Init(Call(route_2)),
                            PortFilter(2) >> [
                                Filter(PROGRAM) >> [
                                    (Output(1) // Output(3)),
                                    Call(send_delayed_sysex, delay=0.1)
                                ],
                                Filter(CTRL) >> (Output(1) // Output(3)),
                                Filter(SYSEX) >> Output(1),
                                SysExFilter(PODXT_DUMP_HEADER) >> [
                                    Call(capture_manual_syx),
                                    Process(extract_ccs) >> Output(3),
                                ],
                            ],
                            PortFilter([1, 3]) >> Filter(PROGRAM|CTRL) >> Output(2),
                            PortFilter(1) >> Filter(SYSEX) >> Output(2),
                            ]
            ),
    3: Scene(SCENE_3_TEXT, [Init(Call(route_3)),
                            PortFilter([1, 2, 3]) >> Filter(PROGRAM) >> [
                                Output(1) // Output(2) // Output(3),
                                Call(send_delayed_sysex, delay=0.1)
                            ],
                            PortFilter(1) >> Filter(SYSEX) >> Output(2),
                            PortFilter(2) >> Filter(SYSEX) >> Output(1),
                            PortFilter([1, 2, 3]) >> Filter(CTRL) >> (Output(1) // Output(2) // Output(3)),
                            PortFilter(2) >> [
                                SysExFilter(PODXT_DUMP_HEADER) >> [
                                    Call(capture_manual_syx),
                                    Process(extract_ccs) >> Output(3),
                                ],
                            ],
                            PortFilter(3) >> CtrlFilter(MC_PAGE_JUMP_CC) >> CtrlValueFilter(0, 8) >> Call(lambda ev: handle_page_jump(ev.value))
                            ]
            ),

    4: Scene(SCENE_4_TEXT, Pass(), init_patch=System('echo "new" > restart.py &')),
}


def start_mididings():
    print("🚀 Starting mididings backend thread...")
    # This blocks the background thread it runs in safely
    mididings_run(scenes=scenes_config,
                  )

## 2. Register mididings to only start once the server is ready
## NiceGUI guarantees app.on_startup only runs once in the final active process
#app.on_startup(lambda: threading.Thread(target=start_mididings, daemon=True).start())

# Start the mididings thread and NiceGUI port watcher task on startup
@app.on_startup
def startup_sequence():
    # Run mididings in a separate background thread so it doesn't block the UI
    threading.Thread(target=start_mididings, daemon=True).start()
    # Start the async port watcher loop
    asyncio.create_task(midi_port_watcher())

# 3. Build the NiceGUI Interface
@ui.page('/')
def main_page():
    ui.button.default_props('no-caps')
    ui.label('PODxt Patch Extractor & Mididings Router').classes('text-lg font-semibold mt-2 mb-1')

    # Midi Device Status
    
    with ui.card().classes('w-full max-w-2xl'):
        ui.label('Midi Device Status:').classes('text-lg font-semibold mt-2 mb-1')

        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-3 w-full'):
            for target in TARGET_PORTS:
                badge = ui.badge(target).classes('w-full justify-center text-sm font-semibold py-2 truncate')
                badge.bind_background_color_from(
                    state["ports_status"],
                    target,
                    backward=lambda found: "positive" if found else "negative",
                )

    # Mididings Scene Control
    with ui.card().classes('w-full max-w-2xl'):
        ui.label('Mididings Scene Control:').classes('text-lg font-semibold mt-2 mb-1')
        with ui.column().classes('w-full'):
           
            sc_buttons[1] = ui.button(SCENE_1_TEXT, color=None, on_click=lambda: select_scene(1)).classes('w-full')
            sc_buttons[2] = ui.button(SCENE_2_TEXT, color=None, on_click=lambda: select_scene(2)).classes('w-full')
            sc_buttons[3] = ui.button(SCENE_3_TEXT, color=None, on_click=lambda: select_scene(3)).classes('w-full')
            
            ui.button(SCENE_4_TEXT, on_click=lambda: engine.switch_scene(4), color='red').props('outline').classes('w-full')
            
            # Set initial state ?? double trigger issue Both startup and UI initialization call switch_scene():
            select_scene(engine.current_scene())
    

    with ui.card().classes('w-full max-w-2xl'):
        ui.label(f'Midi Captain Page Jump Control: (CC {MC_PAGE_JUMP_CC})').classes('text-lg font-semibold mt-2 mb-1')
        
        buttons = []
        with ui.grid(columns=MC_COLUMN_NO).classes('w-full'):
            for i, (name, colour) in enumerate(MC_PAGE_NAMES):
                btn = ui.button(
                    name,
                    on_click=lambda val=i: handle_page_jump(val),
                    color=colour
                ).props('text-color=black').classes('!text-black transition-all')
                buttons.append(btn)

        last_rendered = {'page': None}

        def sync_button_highlights():
            active = midi_state['current_page']
            if active == last_rendered['page']:
                return
            last_rendered['page'] = active

            active_classes = 'ring-4 ring-blue-500 ring-offset-2 shadow-xl scale-105 font-extrabold brightness-110'
            inactive_classes = 'brightness-90'

            for idx, btn in enumerate(buttons):
                if idx == active:
                    btn.classes(add=active_classes, remove=inactive_classes)
                else:
                    btn.classes(add=inactive_classes, remove=active_classes)


        ui.timer(0.05, sync_button_highlights)

# ### Plus part
    # PODxt Patch Backup & Restore Card (Manual Capture + Auto-Name + Edit Description)
    with ui.card().classes('w-full max-w-2xl'):
        ui.label('PODxt Patch Archive  (Manual Backup & Restore):').classes('text-lg font-semibold mt-2 mb-1')

        # Manual Capture Trigger & Status Row
        with ui.row().classes('w-full items-center justify-between'):
            buffer_label = ui.label('Buffer: Idle (Click Capture to grab current tone)').classes('text-sm text-gray-600')
            ui.button(
                'Capture Current Tone',
                icon='download',
                on_click=lambda: (trigger_manual_podxt_capture(), ui.notify('Requesting edit buffer from PODxt...'))
            ).props('outline')

        # Backup Form
        with ui.column().classes('w-full gap-2 mt-2'):
            name_input = ui.input('Patch Name (auto-filled on capture)', placeholder='e.g. 01A Blues Lead').classes('w-full')
            desc_input = ui.input('Description', placeholder='e.g. Bridge pickup, Plexi + Tape Delay').classes('w-full')
            packs_input = ui.input('Model Packs', placeholder='e.g. Metal Shop, FX Junkie, or None').classes('w-full')

            last_capture_seen = {'timestamp': 'None yet'}

            def sync_capture_ui():
                with syx_archive_state["lock"]:
                    raw = syx_archive_state["latest_bytes"]
                    ts = syx_archive_state["last_updated"]
                    detected = syx_archive_state["detected_name"]
                    armed = syx_archive_state["manual_capture_armed"]

                if armed:
                    buffer_label.text = 'Buffer: Waiting for PODxt SysEx reply...'
                elif raw:
                    buffer_label.text = f'Captured: {len(raw)} bytes at {ts}'
                    # Auto-fill Patch Name once per new capture so user edits aren't overwritten
                    if ts != last_capture_seen['timestamp']:
                        last_capture_seen['timestamp'] = ts
                        if detected:
                            name_input.value = detected

            ui.timer(0.25, sync_capture_ui)

            def on_save_click():
                ok, msg = save_current_patch(name_input.value, desc_input.value, packs_input.value)
                ui.notify(msg, type='positive' if ok else 'warning')
                if ok:
                    name_input.value = ''
                    desc_input.value = ''
                    packs_input.value = ''
                    archive_list_ui.refresh()

            ui.button(f'Save Captured Tone to Archive ({ARCHIVE_DIR})', icon='save', on_click=on_save_click, color='primary').classes('w-full')

        ui.separator().classes('my-3')

        # Edit Description Modal Dialog
        edit_state = {'slug': '', 'name': ''}
        with ui.dialog() as edit_dialog, ui.card().classes('w-full max-w-md'):
            edit_title = ui.label('Edit Patch Description').classes('text-lg font-semibold')
            edit_desc_input = ui.input('Description').classes('w-full')
            edit_packs_input = ui.input('Model Packs').classes('w-full')

            def save_edited_description():
                ok, msg = update_patch_metadata(
                    edit_state['slug'],
                    edit_desc_input.value,
                    edit_packs_input.value,
                )
                ui.notify(msg, type='positive' if ok else 'negative')
                edit_dialog.close()
                if ok:
                    archive_list_ui.refresh()

            with ui.row().classes('w-full justify-end gap-2 mt-2'):
                ui.button('Cancel', on_click=edit_dialog.close).props('flat')
                ui.button('Save Changes', on_click=save_edited_description, color='primary')

        # Delete Confirmation Modal Dialog
        delete_state = {'slug': '', 'name': ''}
        with ui.dialog() as delete_dialog, ui.card().classes('w-full max-w-sm'):
            delete_prompt = ui.label('Delete this patch?').classes('text-base font-semibold')
            ui.label('This permanently removes both the .syx file and its metadata.').classes('text-xs text-gray-600')

            def confirm_delete_patch():
                ok, msg = delete_archived_patch(delete_state['slug'])
                ui.notify(msg, type='positive' if ok else 'negative')
                delete_dialog.close()
                if ok:
                    archive_list_ui.refresh()

            with ui.row().classes('w-full justify-end gap-2 mt-3'):
                ui.button('Cancel', on_click=delete_dialog.close).props('flat')
                ui.button('Delete', icon='delete', on_click=confirm_delete_patch, color='negative')

        # Search / Filter Box
        search_input = ui.input(
            placeholder='Search patches by name, description, or model pack...',
            on_change=lambda: archive_list_ui.refresh(),
        ).props('clearable dense outlined').classes('w-full mb-2')
        with search_input.add_slot('prepend'):
            ui.icon('search')

        # Archived Patch Browser & Restore
        @ui.refreshable
        def archive_list_ui():
            patches = list_archived_patches()
            if not patches:
                ui.label('No archived patches yet.').classes('text-sm text-gray-500 italic')
                return

            query = (search_input.value or '').strip().lower()
            if query:
                patches = [
                    p for p in patches
                    if query in p.get('name', '').lower()
                    or query in p.get('slug', '').lower()
                    or query in p.get('description', '').lower()
                    or query in p.get('model_packs', '').lower()
                ]

            if not patches:
                ui.label(f'No patches matching "{search_input.value}".').classes('text-sm text-gray-500 italic')
                return

            with ui.column().classes('w-full gap-2'):
                for p in patches:
                    with ui.row().classes('w-full items-center justify-between p-2 border rounded no-wrap'):
                        with ui.column().classes('gap-0 flex-grow'):
                            ui.label(p.get('name', p['slug'])).classes('font-semibold text-sm')
                            if p.get('description'):
                                ui.label(p['description']).classes('text-xs text-gray-600')
                            else:
                                ui.label('No description').classes('text-xs text-gray-400 italic')
                            if p.get('model_packs'):
                                ui.label(f"Packs: {p['model_packs']}").classes('text-xs text-blue-600')

                        with ui.row().classes('gap-1 shrink-0'):
                            def make_edit(patch=p):
                                def _open_edit():
                                    edit_state['slug'] = patch['slug']
                                    edit_title.text = f"Edit: {patch.get('name', patch['slug'])}"
                                    edit_desc_input.value = patch.get('description', '')
                                    edit_packs_input.value = patch.get('model_packs', '')
                                    edit_dialog.open()
                                return _open_edit

                            def make_delete(patch=p):
                                def _open_delete():
                                    delete_state['slug'] = patch['slug']
                                    delete_state['name'] = patch.get('name', patch['slug'])
                                    delete_prompt.text = f"Delete '{delete_state['name']}'?"
                                    delete_dialog.open()
                                return _open_delete

                            def make_restore(fname=p['syx_file']):
                                def _restore():
                                    ok, msg = restore_archived_patch(fname)
                                    ui.notify(msg, type='positive' if ok else 'negative')
                                return _restore

                            ui.button(icon='edit', on_click=make_edit()).props('flat dense round').tooltip('Edit Description')
                            ui.button(icon='delete', on_click=make_delete(), color='negative').props('flat dense round').tooltip('Delete Patch')
                            ui.button('Load', icon='upload', on_click=make_restore(), color='secondary').props('dense')

        archive_list_ui()

# 4. Strict process guard for the UI runner
if __name__ in {"__main__", "__mp_main__"}:
    # reload=True is now safe because mididings is handled inside app.on_startup
    ui.run(port=8080)
