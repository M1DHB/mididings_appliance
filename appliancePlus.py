import os
from pathlib import Path

# Pin storage folder next to this script BEFORE importing nicegui
BASE_DIR = Path(__file__).resolve().parent
os.environ.setdefault('NICEGUI_STORAGE_PATH', str(BASE_DIR / '.nicegui'))

import json
import re
from datetime import datetime, timezone
import time
import tempfile
import threading
import asyncio
from mididings import *
from mididings.event import CtrlEvent, SysExEvent
from mididings import run as mididings_run
import mididings.engine as engine
from nicegui import app, ui, run
import subprocess
from pod_state import (
    DEVICES,
    DEVICE_BADGE_COLORS,
    DEVICE_ID_MAP,
    connected_pod,
    handle_sysex_reply,
    reset_pod_state,
    send_pod_inquiry,
)


# --- Global Configuration ---
NICE_GUI_PORT = 8080
# PODxt & Bass PODxt Patch Archive & Restore
ARCHIVE_DIR = str(BASE_DIR / "pod_archive")
os.makedirs(ARCHIVE_DIR, exist_ok=True)

# Midi Device Status - Track both PODxt and Bass PODxt alongside other interfaces
TARGET_PORTS = ["rtpmidi", "PODxt", "Bass PODxt", "Pico", "H4MIDI-WC"]

# Load persisted scene from disk (defaults to 3 on first boot)
app.storage.general.setdefault('INITIAL_SCENE', 3)
INITIAL_SCENE = app.storage.general['INITIAL_SCENE']

# Mididings Scene Names
SCENE_1_TEXT = 'Scene 1: POD-DIN, Pod-UI-rtp'
SCENE_2_TEXT = 'Scene 2: PODxt-USB, Midi Captain-USB, Pod-UI-rtp'
SCENE_3_TEXT = 'Scene 3: PODxt-USB, Midi Captain-DIN, Pod-UI-rtp'
SCENE_4_TEXT = 'Scene 4: POD-DIN, Midi Captain-DIN, Pod-UI-rtp'
SCENE_5_TEXT = 'Scene 5: POD-DIN, Midi Captain-USB, Pod-UI-rtp'
SCENE_6_TEXT = 'Scene 6: POD 2.0-DIN, Midi Captain-USB, Pod-UI-DIN'
SCENE_7_TEXT = 'Scene 7: Restart NiceGUI'

# Mididings config
"""# Configure standalone mididings ALSA client with named ports matching pod_stateR2 """
config(
    backend='alsa',
    client_name='appliance',
    initial_scene=INITIAL_SCENE,
    in_ports=['in1UI', 'in2pod', 'in3mc'],
    out_ports=['out1ui', 'out2pod', 'out3mc']
)

# Midi Captain Page Control
MC_PAGE_NAMES = [
    ('PODxt', 'red'), ('POD 2.0', 'orange'), ('Set 3', 'yellow'), ('Set 4', 'green'),
    ('Set 5', 'blue'), ('Set 6', 'magenta'), ('Set 7', 'cyan'), ('Set 8', 'white'),
]
MC_COLUMN_NO = 4
MC_PAGE_PREFIX = 'Set'
MC_PAGE_JUMP_CC = 120


def get_alsa_midi_ports():
    """Runs aconnect -l and returns the raw output string."""
    try:
        return subprocess.check_output(["aconnect", "-l"], text=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def get_active_pod_usb_port() -> str: ## Routing Helper for USB If any!
    """Returns 'Bass PODxt:0' if connected via USB, otherwise defaults to 'PODxt:0'."""
    raw = get_alsa_midi_ports()
    if "bass podxt" in raw.lower():
        return "Bass PODxt:0"
    return "PODxt:0"


# ALSA midi routing
# POD via DIN to Pod-UI via rtpmidi
def route_1():
    subprocess.run(['aconnect', '-x'])
    #subprocess.run(['aconnect', 'rtpmidid:2', 'H4MIDI-WC:1'])
    #subprocess.run(['aconnect', 'H4MIDI-WC:1', 'rtpmidid:2'])
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0'])
    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2'])
    subprocess.run(['aconnect', 'appliance:4', 'H4MIDI-WC:1'])
    subprocess.run(['aconnect', 'H4MIDI-WC:1', 'appliance:1'])

# PODxt or Bass PODxt and Midi Captain via USB, Pod-UI via rtpmidi
def route_2():
    pod_usb = get_active_pod_usb_port()
    subprocess.run(['aconnect', '-x'])
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0'])
    subprocess.run(['aconnect', pod_usb, 'appliance:1'])
    subprocess.run(['aconnect', 'Pico:0', 'appliance:2'])
    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2'])
    subprocess.run(['aconnect', 'appliance:4', pod_usb])
    subprocess.run(['aconnect', 'appliance:5', 'Pico:0'])

# PODxt or Bass PODxt via USB Midi Captain via DIN, Pod-UI via rtpmidi
def route_3():
    pod_usb = get_active_pod_usb_port()
    subprocess.run(['aconnect', '-x'])
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0'])
    subprocess.run(['aconnect', pod_usb, 'appliance:1'])
    subprocess.run(['aconnect', 'H4MIDI-WC:0', 'appliance:2'])
    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2'])
    subprocess.run(['aconnect', 'appliance:4', pod_usb])
    subprocess.run(['aconnect', 'appliance:5', 'H4MIDI-WC:0'])


# POD via DIN, Midi Captain DIN and Pod-UI via rtpmidi
def route_4():
    subprocess.run(['aconnect', '-x'])
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0'])
    subprocess.run(['aconnect', 'H4MIDI-WC:1', 'appliance:1'])
    subprocess.run(['aconnect', 'H4MIDI-WC:0', 'appliance:2'])
    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2'])
    subprocess.run(['aconnect', 'appliance:4', 'H4MIDI-WC:1'])
    subprocess.run(['aconnect', 'appliance:5', 'H4MIDI-WC:0'])

# POD via DIN, Midi Captain USB and Pod-UI via rtpmidi
def route_5():
    subprocess.run(['aconnect', '-x'])
    subprocess.run(['aconnect', 'rtpmidid:2', 'appliance:0'])
    subprocess.run(['aconnect', 'H4MIDI-WC:1', 'appliance:1'])
    subprocess.run(['aconnect', 'Pico:0', 'appliance:2'])
    subprocess.run(['aconnect', 'appliance:3', 'rtpmidid:2'])
    subprocess.run(['aconnect', 'appliance:4', 'H4MIDI-WC:1'])
    subprocess.run(['aconnect', 'appliance:5', 'Pico:0'])

# POD 2.0 DIN, Midi Captain USB and Pod-UI-USB
def route_6():
    subprocess.run(['aconnect', '-x'])
    subprocess.run(['aconnect', 'H4MIDI-WC:0', 'appliance:0'])
    subprocess.run(['aconnect', 'H4MIDI-WC:1', 'appliance:1'])
    subprocess.run(['aconnect', 'Pico:0', 'appliance:2'])
    subprocess.run(['aconnect', 'appliance:3', 'H4MIDI-WC:0'])
    subprocess.run(['aconnect', 'appliance:4', 'H4MIDI-WC:1'])
    subprocess.run(['aconnect', 'appliance:5', 'Pico:0'])


# MIDI Device Status
state = {
    "ports_status": {port: False for port in TARGET_PORTS},
    "available_ports": []
}

async def midi_port_watcher():
    """Background loop that periodically checks for multiple MIDI ports via ALSA's aconnect."""
    while True:
        try:
            raw_output = await run.io_bound(get_alsa_midi_ports)
            state["available_ports"] = [raw_output]
            lower_out = raw_output.lower()

            for target in TARGET_PORTS:
                if target == "PODxt":
                    # Avoid false-positive match on "Bass PODxt" when only Bass PODxt is plugged in
                    cleaned = lower_out.replace("bass podxt", "")
                    found = "podxt" in cleaned
                else:
                    found = target.lower() in lower_out

                if state["ports_status"][target] != found:
                    state["ports_status"][target] = found

        except Exception as e:
            print(f"Error scanning MIDI ports: {e}")
            for target in TARGET_PORTS:
                state["ports_status"][target] = False

        await asyncio.sleep(2)

## POD ID
_rescan_lock = threading.Lock()
_rescan_timer: threading.Timer | None = None


def trigger_pod_rescan(delay: float = 0.25):
    """Resets POD state and schedules a single inquiry after ALSA routing settles."""
    global _rescan_timer
    with _rescan_lock:
        if _rescan_timer is not None:
            _rescan_timer.cancel()
            _rescan_timer = None

        reset_pod_state()

        #timer = threading.Timer(delay, send_pod_inquiry, kwargs={"out_port": 2})
        timer = threading.Timer(delay, send_pod_inquiry)
        timer.daemon = True
        timer.start()
        _rescan_timer = timer


## Rescan for POD on Scene after Change routing
def run_route_and_scan(route_fn):
    def _runner():
        route_fn()
        trigger_pod_rescan()
    return _runner

## PODxt & Bass PODxt Patch Extraction & Decoding
CC_LIST = [
    26,  # compressor  Both
    25,  # stomp       Both
    50,  # mod         Both
    28,  # delay       Both
    22,  # noise gate  Both
    63,  # eq          Both
    36,  # reverb      Not Used - Reverb Shares Delay Slot cc 28 Selected by model
    43,  # wah         Both
]

POD2_ADDR_TO_CC = {
    0: 25,  # distortion_enable
    1: 26,  # drive_enable
    2: 27,  # eq_enable
    3: 28,  # delay_enable
    4: 50,  # effect_enable (trem/rotary/chorus/flanger)
    5: 36,  # reverb_enable
    6: 22,  # noise_gate_enable
    7: 73,  # bright_switch_enable
}

OUTPUT_CHANNEL = 1

PODXT_DUMP_HEADER = [0xF0, 0x00, 0x01, 0x0C, 0x03, 0x74]
BASS_PODXT_DUMP_HEADER = [0xF0, 0x00, 0x01, 0x0C, 0x04, 0x74]
POD2_EDIT_HEADER = [0xF0, 0x00, 0x01, 0x0C, 0x01, 0x01, 0x01]
POD2_PROG_HEADER = [0xF0, 0x00, 0x01, 0x0C, 0x01, 0x01, 0x00]

DATA_OFFSET = 7
ADDR_OFFSET = 32


def extract_ccs(ev):
    raw = bytes(ev.sysex)
    device = detect_device_from_syx(raw)
    events = []

    # Branch 1: POD 2.0
    if device == "POD 2.0" and len(raw) >= 150:
        payload_start = 8 if raw[6] == 0x01 else 9
        decoded = decode_pod2_nibbles(raw[payload_start:-1])
        for addr, cc in POD2_ADDR_TO_CC.items():
            if addr < len(decoded):
                val = 127 if decoded[addr] > 0 else 0
                events.append(CtrlEvent(ev.port, OUTPUT_CHANNEL, cc, val))
        print("extracting POD 2.0 CCs")
        return events

    # Branch 2: PODxt / Bass PODxt
    for cc in CC_LIST:
        byte_index = DATA_OFFSET + cc + ADDR_OFFSET
        if byte_index >= len(raw):
            continue
        value = raw[byte_index] & 0x7F
        events.append(CtrlEvent(ev.port, OUTPUT_CHANNEL, cc, value))
    print("extracting CCs")
    return events


def request_active_edit_buffer():
    """Sends a targeted Edit Buffer request on 'out2pod' based on connected_pod."""
    if not engine.active():
        return

    dev_id = connected_pod.get("sysex_id")

    if dev_id in (0x03, 0x04):
        engine.output_event(SysExEvent("out2pod", [0xF0, 0x00, 0x01, 0x0C, dev_id, 0x75, 0xF7]))
    elif dev_id == 0x01:
        legacy_id = connected_pod.get("legacy_id", 0x01)
        engine.output_event(SysExEvent("out2pod", [0xF0, 0x00, 0x01, 0x0C, legacy_id, 0x00, 0x01, 0xF7]))
    else:
        engine.output_event(SysExEvent("out2pod", [0xF0, 0x00, 0x01, 0x0C, 0x03, 0x75, 0xF7]))
        t = threading.Timer(
            0.15,
            lambda: engine.active() and engine.output_event(
                SysExEvent("out2pod", [0xF0, 0x00, 0x01, 0x0C, 0x04, 0x75, 0xF7])
            ),
        )
        t.daemon = True
        t.start()


def send_delayed_sysex(ev, delay=0.1):
    threading.Timer(delay, request_active_edit_buffer).start()


# Thread-safe buffer updated ONLY when manual_capture_armed is True
syx_archive_state = {
    "manual_capture_armed": False,
    "latest_bytes": None,
    "detected_name": "",
    "detected_device": "Unknown",
    "last_updated": "None yet",
    "lock": threading.Lock(),
}

def detect_device_from_syx(raw: bytes) -> str:
    """Identifies POD 2.0, PODxt, or Bass PODxt from byte 4 of the Line 6 SysEx header."""
    if len(raw) > 5 and raw[:4] == b"\xf0\x00\x01\x0c":
        return DEVICE_ID_MAP.get(raw[4], f"Unknown (0x{raw[4]:02X})")
    return "Unknown"

def decode_pod2_nibbles(nibble_bytes: bytes) -> bytes:
    """Combines pairs of [high_nibble, low_nibble] bytes into actual 8-bit bytes."""
    return bytes(
        ((nibble_bytes[i] & 0x0F) << 4) | (nibble_bytes[i + 1] & 0x0F)
        for i in range(0, len(nibble_bytes) - 1, 2)
    )

def extract_pod_patch_name(raw: bytes) -> str:
    """Extracts the 16-character patch name for PODxt, Bass PODxt, or POD 2.0."""
    device = detect_device_from_syx(raw)

    # POD 2.0 Edit Buffer (01 01 01) or Program Dump (01 01 00)
    if device == "POD 2.0" and len(raw) >= 150:
        payload_start = 8 if raw[6] == 0x01 else 9
        decoded = decode_pod2_nibbles(raw[payload_start:-1])
        if len(decoded) >= 55 + 16:
            return decoded[55 : 55 + 16].decode("ascii", errors="ignore").strip()
        return ""

    # PODxt / Bass PODxt ASCII extraction
    if len(raw) >= DATA_OFFSET + 16:
        candidate = raw[DATA_OFFSET : DATA_OFFSET + 16]
        if all(0x20 <= b <= 0x7E for b in candidate):
            name = candidate.decode("ascii").strip()
            if name:
                return name
    return ""


def capture_manual_syx(ev):
    """Non-blocking mididings Call() handler for manual backup captures."""
    raw = bytes(ev.sysex)
    if len(raw) < 150:
        return

    with syx_archive_state["lock"]:
        if not syx_archive_state["manual_capture_armed"]:
            return
        syx_archive_state["manual_capture_armed"] = False
        syx_archive_state["latest_bytes"] = raw
        syx_archive_state["detected_name"] = extract_pod_patch_name(raw)
        syx_archive_state["detected_device"] = detect_device_from_syx(raw)
        syx_archive_state["last_updated"] = datetime.now().strftime("%H:%M:%S")


def trigger_manual_podxt_capture():
    """Arms manual capture and sends a single clean Edit Buffer request."""
    with syx_archive_state["lock"]:
        syx_archive_state["manual_capture_armed"] = True

    request_active_edit_buffer()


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

def _safe_archive_path(filename: str) -> Path:
    """Resolves a filename strictly inside ARCHIVE_DIR, stripping any directory parts."""
    safe_name = Path(filename).name
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError(f"Invalid archive filename: {filename!r}")
    return Path(ARCHIVE_DIR) / safe_name

def _build_unique_slug(device: str, clean_name: str) -> tuple[str, str]:
    """Returns (unique_slug, display_name), appending _2 / (2) on collision."""
    prefix = DEVICES.get(device, {}).get("prefix", "pod_")

    sanitized = re.sub(r"[^a-zA-Z0-9_-]+", "_", clean_name).strip("_")
    if not sanitized:
        sanitized = datetime.now().strftime("Patch_%Y%m%d_%H%M%S")

    base_slug = f"{prefix}{sanitized}"
    slug = base_slug
    display_name = clean_name
    counter = 2

    while (Path(ARCHIVE_DIR) / f"{slug}.syx").exists() or (Path(ARCHIVE_DIR) / f"{slug}.json").exists():
        slug = f"{base_slug}_{counter}"
        display_name = f"{clean_name} ({counter})"
        counter += 1

    return slug, display_name

def _atomic_write_bytes(target: Path, data: bytes) -> None:
    """Writes bytes via a temp file in the same directory + fsync + atomic rename."""
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def save_current_patch(name: str, description: str, packs: str) -> tuple[bool, str]:
    """Saves the manually captured .syx dump and JSON metadata atomically."""
    with syx_archive_state["lock"]:
        raw = syx_archive_state["latest_bytes"]
        device = syx_archive_state["detected_device"]

    if not raw:
        return False, "No manual capture buffered yet. Click 'Capture Current Tone' first."

    clean_name = name.strip() or datetime.now().strftime("Patch_%Y%m%d_%H%M%S")
    slug, display_name = _build_unique_slug(device, clean_name)

    syx_filename = f"{slug}.syx"
    syx_path = _safe_archive_path(syx_filename)
    meta_path = _safe_archive_path(f"{slug}.json")

    meta = {
        "slug": slug,
        "name": display_name,
        "device": device,
        "syx_file": syx_filename,
        "bytes": len(raw),
        "description": description.strip(),
        "model_packs": packs.strip(),
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }

    _atomic_write_bytes(syx_path, raw)
    _atomic_write_bytes(meta_path, json.dumps(meta, indent=2).encode("utf-8"))

    return True, f"Saved [{device}] '{display_name}' as {slug} ({len(raw)} bytes)"


def update_patch_metadata(slug: str, new_description: str, new_packs: str) -> tuple[bool, str]:
    """Atomically updates the description and model packs in an existing patch's JSON file."""
    try:
        meta_path = _safe_archive_path(f"{slug}.json")
    except ValueError as e:
        return False, str(e)

    if not meta_path.exists():
        return False, f"Metadata file missing for {slug}"

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["description"] = new_description.strip()
    meta["model_packs"] = new_packs.strip()
    meta["updated_at"] = datetime.now(timezone.utc).isoformat()

    _atomic_write_bytes(meta_path, json.dumps(meta, indent=2).encode("utf-8"))
    return True, f"Updated description for '{meta.get('name', slug)}'"


def restore_archived_patch(syx_filename: str) -> tuple[bool, str]:
    """Sends an archived .syx file back to the connected POD if the device family matches."""
    if not engine.active():
        return False, "MIDI engine is not active"

    try:
        syx_path = _safe_archive_path(syx_filename)
    except ValueError as e:
        return False, str(e)

    if not syx_path.exists():
        return False, f"File missing: {syx_path.name}"

    raw = syx_path.read_bytes()
    if not (raw.startswith(b"\xf0") and raw.endswith(b"\xf7")):
        return False, "Invalid SysEx framing (missing F0/F7)"

    patch_device = detect_device_from_syx(raw)
    connected_family = connected_pod.get("family")

    # Block mismatched hardware when a POD is detected
    if connected_pod.get("detected") and connected_family and patch_device != connected_family:
        return False, f"Device mismatch: patch is for {patch_device}, but {connected_pod.get('model')} is connected"

    engine.output_event(SysExEvent("out2pod", list(raw)))
    return True, f"Sent [{patch_device}] {syx_path.name} ({len(raw)} bytes) to POD"



def delete_archived_patch(slug: str) -> tuple[bool, str]:
    """Deletes both the .syx binary dump and its .json metadata file from disk."""
    try:
        syx_path = _safe_archive_path(f"{slug}.syx")
        meta_path = _safe_archive_path(f"{slug}.json")
    except ValueError as e:
        return False, str(e)

    removed = False
    for path in (syx_path, meta_path):
        if path.exists():
            path.unlink()
            removed = True

    if not removed:
        return False, f"Files not found for '{slug}'"
    return True, f"Deleted '{slug}' from archive"

# Shared state updated by both UI clicks and mididings Call()
midi_state = {'current_page': 0}


def handle_page_jump(val):
    if midi_state['current_page'] == val:
        return

    midi_state['current_page'] = val

    ev = CtrlEvent('out3mc', OUTPUT_CHANNEL, MC_PAGE_JUMP_CC, val)
    engine.output_event(ev)
    send_delayed_sysex(ev)


# Mididings Scene Control Button Colours
sc_buttons = {}


def update_scene_buttons(active_scene: int):
    """Updates button colours only (safe to call on browser connect/refresh)."""
    for num, btn in sc_buttons.items():
        btn.props(f'color={"green" if num == active_scene else "grey"}')


def select_scene(scene_num: int):
    """Switches mididings scene, saves it to disk for reboot persistence, and updates UI buttons."""
    global INITIAL_SCENE
    INITIAL_SCENE = scene_num
    app.storage.general['INITIAL_SCENE'] = scene_num
    engine.switch_scene(scene_num)
    update_scene_buttons(scene_num)
    
    ## ui.notify(f'Test {connected_pod["model"]}', group=False)

# Common SysEx Dump handler
POD_DUMP_FILTER = Fork([
    SysExFilter(PODXT_DUMP_HEADER),
    SysExFilter(BASS_PODXT_DUMP_HEADER),
    SysExFilter(POD2_EDIT_HEADER),
    SysExFilter(POD2_PROG_HEADER),
])

## TESTING see Scene 3
# Exact byte sequence for F0 00 01 0C 03 72 F7
#PODXT_SYNC_COMPLETE = [0xf0, 0x00, 0x01, 0x0c, 0x03, 0x72, 0xf7]
#
#def on_podxt_sync(ev):
#    print("PODxt dump/sync complete!")
#    # Your custom logic here...


# Add this SysEx listener alongside your normal routing (its in midings control)
sysex_listener = PortFilter('in2pod') >> Filter(SYSEX) >> Call(handle_sysex_reply) >> Discard()

# Mididings Scenes
scenes_config = {
    1: Scene(SCENE_1_TEXT, [Init(Call(run_route_and_scan(route_1))),
                            PortFilter('in1UI') >> Output('out2pod'),
                            PortFilter('in2pod') >> Output('out1ui'),
                            POD_DUMP_FILTER >> [
                                            Call(capture_manual_syx),
                                            Process(extract_ccs) >> Output('out3mc'),
                                        ],
    ]),
    2: Scene(SCENE_2_TEXT, [Init(Call(run_route_and_scan(route_2))),
        PortFilter('in2pod') >> [
            Filter(PROGRAM) >> [
                (Output('out1ui') // Output('out3mc')),
                #Call(send_delayed_sysex, delay=0.1)
                Call(send_delayed_sysex)
            ],
            Filter(CTRL) >> (Output('out1ui') // Output('out3mc')),
            Filter(SYSEX) >> Output('out1ui'),
            POD_DUMP_FILTER >> [
                Call(capture_manual_syx),
                Process(extract_ccs) >> Output('out3mc'),
            ],
        ],
        PortFilter(['in1UI', 'in3mc']) >> Filter(PROGRAM | CTRL) >> Output('out2pod'),
        PortFilter('in1UI') >> Filter(SYSEX) >> Output('out2pod'),
        PortFilter('in3mc') >> CtrlFilter(MC_PAGE_JUMP_CC) >> CtrlValueFilter(0, 8) >> Call(lambda ev: handle_page_jump(ev.value)),
    ]),
    3: Scene(SCENE_3_TEXT, [Init(Call(run_route_and_scan(route_3))),
            PortFilter('in2pod') >> [
                Filter(PROGRAM) >> [
                    (Output('out1ui') // Output('out3mc')),
                    #Call(send_delayed_sysex, delay=0.1)
                    Call(send_delayed_sysex)
                ],
                Filter(CTRL) >> (Output('out1ui') // Output('out3mc')),
                Filter(SYSEX) >> Output('out1ui'),
                POD_DUMP_FILTER >> [
                    Call(capture_manual_syx),
                    Process(extract_ccs) >> Output('out3mc'),
                ],
            ],
            PortFilter(['in1UI', 'in3mc']) >> Filter(PROGRAM | CTRL) >> Output('out2pod'),
            PortFilter('in1UI') >> Filter(SYSEX) >> Output('out2pod'),
            #PortFilter(1) >> SysExFilter(PODXT_SYNC_COMPLETE) >> Call(on_podxt_sync),
            #PortFilter(1) >> SysExFilter(PODXT_SYNC_COMPLETE) >> Call(send_delayed_sysex) >> Print(),
            PortFilter('in3mc') >> CtrlFilter(MC_PAGE_JUMP_CC) >> CtrlValueFilter(0, 8) >> Call(lambda ev: handle_page_jump(ev.value)),
        ]),
    4: Scene(SCENE_4_TEXT, [Init(Call(run_route_and_scan(route_4))),
        PortFilter(['in1UI', 'in2pod', 'in3mc']) >> Filter(PROGRAM) >> [
            Output('out1ui') // Output('out2pod') // Output('out3mc'),
            #Call(send_delayed_sysex, delay=0.1)
            Call(send_delayed_sysex)
        ],
        PortFilter('in1UI') >> Filter(SYSEX) >> Output('out2pod'),
        PortFilter('in2pod') >> Filter(SYSEX) >> Output('out1ui'),
        PortFilter(['in1UI', 'in2pod', 'in3mc']) >> Filter(CTRL) >> (Output('out1ui') // Output('out2pod') // Output('out3mc')),
        PortFilter('in2pod') >> [
            POD_DUMP_FILTER >> [
                Call(capture_manual_syx),
                Process(extract_ccs) >> Output('out3mc'),
            ],
        ],
        PortFilter('in3mc') >> CtrlFilter(MC_PAGE_JUMP_CC) >> CtrlValueFilter(0, 8) >> Call(lambda ev: handle_page_jump(ev.value))
    ]),
    5: Scene(SCENE_5_TEXT, [Init(Call(run_route_and_scan(route_5))),
            PortFilter(['in1UI', 'in2pod', 'in3mc']) >> Filter(PROGRAM) >> [
                Output('out1ui') // Output('out2pod') // Output('out3mc'),
                Call(send_delayed_sysex, delay=0.1)
            ],
            PortFilter('in1UI') >> Filter(SYSEX) >> Output('out2pod'),
            PortFilter('in2pod') >> Filter(SYSEX) >> Output('out1ui'),
            PortFilter(['in1UI', 'in2pod', 'in3mc']) >> Filter(CTRL) >> (Output('out1ui') // Output('out2pod') // Output('out3mc')),
            PortFilter('in2pod') >> [
                POD_DUMP_FILTER >> [
                    Call(capture_manual_syx),
                    Process(extract_ccs) >> Output('out3mc'),
                ],
            ],
            PortFilter('in3mc') >> CtrlFilter(MC_PAGE_JUMP_CC) >> CtrlValueFilter(0, 8) >> Call(lambda ev: handle_page_jump(ev.value))
        ]),
    6: Scene(SCENE_6_TEXT, [Init(Call(run_route_and_scan(route_6))),
            PortFilter(['in1UI', 'in2pod', 'in3mc']) >> Filter(PROGRAM) >> [
                Output('out1ui') // Output('out2pod') // Output('out3mc'),
                #Call(send_delayed_sysex, delay=0.1)
                Call(send_delayed_sysex)
            ],
            PortFilter('in1UI') >> Filter(SYSEX) >> Output('out2pod'),
            PortFilter('in2pod') >> Filter(SYSEX) >> Output('out1ui'),
            PortFilter(['in1UI', 'in2pod', 'in3mc']) >> Filter(CTRL) >> (Output('out1ui') // Output('out2pod') // Output('out3mc')),
            PortFilter('in2pod') >> [
                POD_DUMP_FILTER >> [
                    Call(capture_manual_syx),
                    Process(extract_ccs) >> Output('out3mc'),
                ],
            ],
            PortFilter('in3mc') >> CtrlFilter(MC_PAGE_JUMP_CC) >> CtrlValueFilter(0, 8) >> Call(lambda ev: handle_page_jump(ev.value))
        ]),
    7: Scene(SCENE_7_TEXT, Pass(), init_patch=System(f'echo "new" > {BASE_DIR}/restart.py &')),
}


def start_mididings():
    print(f"🚀 Starting mididings backend thread in Scene {INITIAL_SCENE}...")
    mididings_run(scenes=scenes_config,
                  control = sysex_listener
                )


@app.on_startup
def startup_sequence():
    threading.Thread(target=start_mididings, daemon=True).start()
    asyncio.create_task(midi_port_watcher())
   

#  Build the NiceGUI Interface

# Shared Top Navigation Helper
def render_nav(active_route: str):
    ui.button.default_props('no-caps')
    with ui.row().classes('w-full max-w-2xl items-center justify-between mt-0 mb-0'):
        #ui.label('Line 6 POD Patch Extractor & Mididings Router').classes('text-lg font-semibold')
        ui.label('Line 6 POD Patch Extractor & Mididings Router').classes('text-lg font-semibold')
        with ui.row().classes('gap-2'):
            ui.button('Router & Control', on_click=lambda: ui.navigate.to('/')).props(
                'unelevated' if active_route == '/' else 'outline'
            ).classes('text-sm')
            ui.button('Patch Archive', on_click=lambda: ui.navigate.to('/archive')).props(
                'unelevated' if active_route == '/archive' else 'outline'
            ).classes('text-sm')


TAP_TEMPO_CC = 64

SUBDIVISIONS = {
    2.0:    "1/2 (Half Note)",
    1.5:    "1/4. (Dotted Quarter)",
    1.0:    "1/4 (Quarter)",
    0.75:   "1/8. (Dotted Eighth)",
    0.6667: "1/4T (Quarter Triplet)",
    0.5:    "1/8 (Eighth)",
    0.3333: "1/8T (Eighth Triplet)",
    0.25:   "1/16 (Sixteenth)",
}

_tempo_lock = threading.Lock()

tempo_state = {
    "bpm": 120,
    "subdivision": 1.0,
    "active_timers": [],
}

def send_cc64_pulse():
    """Fires a single CC 64 pulse to both the POD (port 2) and pod_ui (port 1)."""
    engine.output_event(CtrlEvent('out2pod', OUTPUT_CHANNEL, TAP_TEMPO_CC, 127))
    engine.output_event(CtrlEvent('out1ui', OUTPUT_CHANNEL, TAP_TEMPO_CC, 127))

def apply_numeric_tempo(bpm: float, subdivision: float = 1.0, pulses: int = 3):
    """Sends spaced CC 64 pulses to lock in an exact BPM + note subdivision on the POD."""
    bpm = max(30.0, min(300.0, float(bpm or 120)))
    interval_sec = (60.0 / bpm) * subdivision
    ms = round(interval_sec * 1000)

    with _tempo_lock:
        tempo_state["bpm"] = round(bpm)
        tempo_state["subdivision"] = subdivision

        for t in tempo_state["active_timers"]:
            t.cancel()
        tempo_state["active_timers"].clear()

        # Pulse 1 immediately; remaining pulses spaced by exact multiples of interval_sec
        send_cc64_pulse()
        for step in range(1, pulses):
            t = threading.Timer(interval_sec * step, send_cc64_pulse)
            t.daemon = True
            t.start()
            tempo_state["active_timers"].append(t)

    ui.notify(f"Set Tempo: {round(bpm)} BPM ({SUBDIVISIONS.get(subdivision, '')} = {ms} ms)", type="positive")


# Main Page: Router & MIDI Controls
@ui.page('/')
def main_page():
    render_nav('/')

    ui.tooltip.default_classes('text-base px-2 py-1')
    
    # Midi Device Status
    with ui.card().classes('w-full max-w-2xl'):
        ui.label('Midi Device Status:').classes('text-lg font-semibold mt-0 mb-0')

        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-3 w-full'):
            for target in TARGET_PORTS:
                badge = ui.badge(target).classes('w-full justify-center text-sm font-semibold py-2 truncate')
                badge.bind_background_color_from(
                    state["ports_status"],
                    target,
                    backward=lambda found: "positive" if found else "negative",
                )

    # Mididings Scene Control
        # Mididings Scene Control
    with ui.card().classes('w-full max-w-2xl'):
        with ui.row().classes('w-full items-center justify-between mt-0 mb-0'):
            ui.label('Mididings Scene Control:').classes('text-lg font-semibold')
            def rescan_pod():
                trigger_pod_rescan(delay=0.05)
                ui.notify('Probing for connected POD...', type='info')

            with ui.row().classes('items-center gap-1'):
               pod_badge = ui.badge('No POD Detected', color='grey').classes('text-sm font-semibold py-1 px-3')
               pod_badge.bind_text_from(
                   connected_pod,
                   'model',
                   backward=lambda m: f'{m} (v{connected_pod["firmware"]})' if m else 'No POD Detected'
               )
               pod_badge.bind_background_color_from(
                   connected_pod,
                   'detected',
                   backward=lambda ok: 'positive' if ok else 'grey'
               )
               ui.button(icon='refresh', on_click=rescan_pod).props('flat dense round').tooltip('Re-scan POD')

        with ui.column().classes('w-full'):
            sc_buttons[1] = ui.button(SCENE_1_TEXT, color=None, on_click=lambda: select_scene(1)).classes('w-full').tooltip('POD DIN Direct to UI using rtpmidi')
            sc_buttons[2] = ui.button(SCENE_2_TEXT, color=None, on_click=lambda: select_scene(2)).classes('w-full').tooltip('PODxt or Bass PODxt and Midi Captain via USB, Pod-UI via rtpmidi')
            sc_buttons[3] = ui.button(SCENE_3_TEXT, color=None, on_click=lambda: select_scene(3)).classes('w-full').tooltip('PODxt or Bass PODxt and Midi Captain via DIN, Pod-UI via rtpmidi')
            sc_buttons[4] = ui.button(SCENE_4_TEXT, color=None, on_click=lambda: select_scene(4)).classes('w-full').tooltip('POD DIN, Midi Captain DIN and Pod-UI via rtpmidi')
            sc_buttons[5] = ui.button(SCENE_5_TEXT, color=None, on_click=lambda: select_scene(5)).classes('w-full').tooltip('POD DIN, Midi Captain USB and Pod-UI via rtpmidi')
            sc_buttons[6] = ui.button(SCENE_6_TEXT, color=None, on_click=lambda: select_scene(6)).classes('w-full').tooltip('POD 2.0 DIN, Midi Captain USB and Pod-UI via DIN (see rtpmidi note on Github)')
            ui.button(SCENE_7_TEXT, on_click=lambda: engine.switch_scene(7), color='red').props('outline').classes('w-full')


            # Highlight active button without re-triggering engine.switch_scene()
            active = engine.current_scene() if engine.active() else app.storage.general['INITIAL_SCENE']
            update_scene_buttons(active)

    # Midi Captain Page Jump Control
    with ui.card().classes('w-full max-w-2xl'):
        ui.label(f'Midi Captain Page Jump Control: (CC {MC_PAGE_JUMP_CC})').classes('text-lg font-semibold mt-0 mb-0')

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

    # Numeric BPM & Note Value Control
    with ui.card().classes('w-full max-w-2xl'):
        ui.label(f'Tap Tempo Control: (CC {TAP_TEMPO_CC}):').classes('text-lg font-semibold mt-0 mb-0')

        with ui.row().classes('w-full items-center gap-3 no-wrap'):
            bpm_input = ui.number(
                label='BPM',
                value=tempo_state['bpm'],
                min=30,
                max=300,
                step=1,
                precision=0,
            ).props('outlined dense').classes('w-28')

            subdiv_select = ui.select(
                options=SUBDIVISIONS,
                value=tempo_state['subdivision'],
                label='Note Value',
            ).props('outlined dense').classes('flex-grow')

            ui.button(
                'Set Tempo',
                icon='speed',
                on_click=lambda: apply_numeric_tempo(bpm_input.value, subdiv_select.value),
                color='primary',
            ).classes('px-5 py-2')

        # Quick BPM Preset Buttons
        def set_preset_bpm(preset_val: int):
            bpm_input.value = preset_val
            apply_numeric_tempo(preset_val, subdiv_select.value)

        with ui.row().classes('w-full items-center gap-2 mt-0'):
            ui.label('Presets:').classes('text-xs text-gray-500 font-medium')
            for preset_bpm in (60, 80, 100, 120, 140):
                ui.button(
                    f'{preset_bpm} BPM',
                    on_click=lambda val=preset_bpm: set_preset_bpm(val),
                ).props('outline dense').classes('text-xs px-3')


# Second Page: POD Patch Backup & Restore
@ui.page('/archive')
def archive_page():
    render_nav('/archive')

    ui.tooltip.default_classes('text-base px-2 py-1')

    ui.input.default_props('outlined')  # 'outlined' is optional, looks great with dense

    ITEMS_PER_PAGE = 8
    page_state = {'current': 1}

    with ui.card().classes('w-full max-w-2xl'):
        ui.label('POD Patch Archive (Manual Backup & Restore):').classes('text-lg font-semibold mt-0 mb-0')

        # Manual Capture Trigger & Status Row
        with ui.row().classes('w-full items-center justify-between'):
            buffer_label = ui.label('Buffer: Idle (Click Capture to grab current tone)').classes('text-sm text-gray-600')
            ui.button(
                'Capture Current Tone',
                icon='download',
                on_click=lambda: (trigger_manual_podxt_capture(), ui.notify('Requesting edit buffer from POD'))
            ).props('outline').tooltip('Capture Current Tone from POD')

        # Backup Form
        with ui.column().classes('w-full gap-2 mt-0'):
            name_input = ui.input('Patch Name (auto-filled on capture)', placeholder='e.g. 01A Blues Lead / Ampeg SVT / Plexi Crunch').classes('w-full')
            desc_input = ui.input('Description', placeholder='e.g. Bridge pickup, Plexi + Tape Delay').classes('w-full')
            packs_input = ui.input('Model Packs / Notes', placeholder='e.g. Metal Shop, Bass Expansion, or N/A for POD 2.0').classes('w-full')

            last_capture_seen = {'timestamp': 'None yet'}

            def sync_capture_ui():
                with syx_archive_state["lock"]:
                    raw = syx_archive_state["latest_bytes"]
                    ts = syx_archive_state["last_updated"]
                    detected = syx_archive_state["detected_name"]
                    device = syx_archive_state["detected_device"]
                    armed = syx_archive_state["manual_capture_armed"]

                if armed:
                    buffer_label.text = 'Buffer: Waiting for POD SysEx reply...'
                elif raw:
                    buffer_label.text = f'Captured [{device}]: {len(raw)} bytes at {ts}'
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
                    page_state['current'] = 1
                    archive_list_ui.refresh()

            ui.button(
                f'Save Captured Tone to Archive ({ARCHIVE_DIR})',
                icon='save',
                on_click=on_save_click,
                color='primary'
            ).classes('w-full')

        ui.separator().classes('my-1')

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

            with ui.row().classes('w-full justify-end gap-2 mt-0'):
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

        # Search & Device Filter Row
        def on_filter_change():
            page_state['current'] = 1
            archive_list_ui.refresh()

        with ui.row().classes('w-full items-center gap-2 mb-0'):
            search_input = ui.input(
                placeholder='Search patches by name, description, or pack...',
                on_change=on_filter_change,
            ).props('clearable dense outlined').classes('flex-grow')
            with search_input.add_slot('prepend'):
                ui.icon('search')
           
            device_filter = ui.select(
                options=['All', *DEVICES.keys()],
                value='All',
                on_change=on_filter_change,
            ).props('dense outlined').classes('w-36')

            sort_filter = ui.select(
                options={
                    'newest': 'Newest First',
                    'oldest': 'Oldest First',
                    'name_asc': 'Name (A-Z)',
                    'name_desc': 'Name (Z-A)',
                },
                value='newest',
                on_change=on_filter_change,
            ).props('dense outlined').classes('w-36')


        # Archived Patch Browser & Restore (Paged)
        @ui.refreshable
        def archive_list_ui():
            patches = list_archived_patches()
            if not patches:
                ui.label('No archived patches yet.').classes('text-sm text-gray-500 italic')
                return

            selected_dev = device_filter.value
            if selected_dev and selected_dev != 'All':
                patches = [p for p in patches if p.get('device', 'Unknown') == selected_dev]

            query = (search_input.value or '').strip().lower()
            if query:
                patches = [
                    p for p in patches
                    if query in p.get('name', '').lower()
                    or query in p.get('slug', '').lower()
                    or query in p.get('description', '').lower()
                    or query in p.get('model_packs', '').lower()
                    or query in p.get('device', '').lower()
                ]

            if not patches:
                ui.label('No matching patches found.').classes('text-sm text-gray-500 italic')
                return

            sort_mode = sort_filter.value
            if sort_mode == 'name_asc':
                patches.sort(key=lambda p: p.get('name', p['slug']).lower())
            elif sort_mode == 'name_desc':
                patches.sort(key=lambda p: p.get('name', p['slug']).lower(), reverse=True)
            elif sort_mode == 'newest':
                patches.sort(key=lambda p: p.get('saved_at', ''), reverse=True)
            elif sort_mode == 'oldest':
                patches.sort(key=lambda p: p.get('saved_at', ''))


            # Calculate pagination bounds
            total_items = len(patches)
            total_pages = max(1, (total_items + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE)
            if page_state['current'] > total_pages:
                page_state['current'] = total_pages

            start_idx = (page_state['current'] - 1) * ITEMS_PER_PAGE
            visible_patches = patches[start_idx : start_idx + ITEMS_PER_PAGE]

            with ui.column().classes('w-full gap-2'):
                for p in visible_patches:
                    dev_label = p.get('device', 'Unknown')
                    badge_color = DEVICE_BADGE_COLORS.get(dev_label, 'teal')

                    with ui.row().classes('w-full items-center justify-between p-2 border rounded no-wrap'):
                        with ui.column().classes('gap-0 flex-grow'):
                            with ui.row().classes('items-center gap-2'):
                                ui.badge(dev_label, color=badge_color).props('dense')
                                ui.label(p.get('name', p['slug'])).classes('font-semibold text-sm')
                                ui.label(p.get('syx_file', '')).classes('text-xs text-gray-400 font-mono')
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

            # Pagination Controls
            if total_pages > 1:
                def on_page_change(e):
                    page_state['current'] = e.value
                    archive_list_ui.refresh()

                with ui.row().classes('w-full items-center justify-between mt-3'):
                    ui.label(
                        f'Showing {start_idx + 1}–{min(start_idx + ITEMS_PER_PAGE, total_items)} of {total_items}'
                    ).classes('text-xs text-gray-500')
                    ui.pagination(
                        1, total_pages, direction_links=True, value=page_state['current'], on_change=on_page_change
                    ).props('max-pages=6 boundary-numbers dense')

        archive_list_ui()


#  Strict process guard for the UI runner
if __name__ in {"__main__", "__mp_main__"}:
    ui.run(port=NICE_GUI_PORT)
