import mididings.engine as engine
import mididings.event as event

# Single source of truth for Line 6 SysEx patch families, prefixes, and UI badge colors
DEVICES = {
    "POD 2.0":    {"id": 0x01, "prefix": "pod2_", "color": "orange"},
    "PODxt":      {"id": 0x03, "prefix": "gtr_",  "color": "teal"},
    "Bass PODxt": {"id": 0x04, "prefix": "bass_", "color": "purple"},
}

DEVICE_ID_MAP = {cfg["id"]: name for name, cfg in DEVICES.items()}
DEVICE_BADGE_COLORS = {name: cfg["color"] for name, cfg in DEVICES.items()}

# Maps Universal Device Inquiry (family, member) -> (exact_model_name, patch_family)
LINE6_MODELS = {
    ((0x00, 0x00), (0x00, 0x01)): ("POD / POD 2.0 / POD Pro", "POD 2.0"),
    ((0x00, 0x00), (0x01, 0x00)): ("POD / POD 2.0 / POD Pro", "POD 2.0"),
    ((0x00, 0x00), (0x00, 0x03)): ("POD 2.0",                 "POD 2.0"),
    ((0x00, 0x00), (0x00, 0x02)): ("Bass POD / Bass POD Pro", "POD 2.0"),
    ((0x00, 0x00), (0x02, 0x00)): ("Bass POD / Bass POD Pro", "POD 2.0"),
    ((0x00, 0x00), (0x00, 0x04)): ("Floor POD",               "POD 2.0"),
    ((0x00, 0x00), (0x00, 0x05)): ("Floor POD Plus",          "POD 2.0"),
    ((0x03, 0x00), (0x02, 0x00)): ("PODxt",                   "PODxt"),
    ((0x03, 0x00), (0x00, 0x00)): ("PODxt Pro / Live",        "PODxt"),
    ((0x03, 0x00), (0x01, 0x00)): ("PODxt Pro / Live",        "PODxt"),
    ((0x03, 0x00), (0x03, 0x00)): ("Bass PODxt",              "Bass PODxt"),
    ((0x03, 0x00), (0x04, 0x00)): ("Bass PODxt Pro",          "Bass PODxt"),
    ((0x03, 0x00), (0x05, 0x00)): ("Bass PODxt Live",         "Bass PODxt"),
    ((0x03, 0x00), (0x06, 0x00)): ("Pocket POD",              "PODxt"),
}

connected_pod = {
    "detected": False,
    "model": None,
    "family": None,     # "POD 2.0", "PODxt", or "Bass PODxt"
    "sysex_id": None,   # 0x01, 0x03, or 0x04
    "firmware": None,
    "legacy_id": None,
}


def send_pod_inquiry(out_port='out2pod'):
    """Call this from any thread or asyncio task once mididings is running."""
    if not engine.active():
        return
    inquiry = [0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7]
    engine.output_event(event.SysExEvent(out_port, inquiry))


def format_firmware(family, data):
    if family == (0x03, 0x00):
        # PODxt series sends raw integer bytes: [00, major, 00, minor] -> "3.01"
        return f"{data[13]}.{data[15]:02d}"
    # Legacy POD 2.0 sends ASCII digits: "0254" -> "2.54"
    raw = "".join(chr(b) for b in data[12:16])
    if raw.isdigit() and len(raw) == 4:
        return f"{int(raw[:2])}.{raw[2:]}"
    return raw or "?"


def reset_pod_state():
    """Call this if the MIDI port disconnects so stale device info isn't kept."""
    connected_pod["detected"] = False
    connected_pod["model"] = None
    connected_pod["family"] = None
    connected_pod["sysex_id"] = None
    connected_pod["firmware"] = None
    connected_pod["legacy_id"] = None


def handle_sysex_reply(ev):
    """Mididings Call() handler that updates connected_pod in-place."""
    data = list(ev.sysex)
    if len(data) >= 17 and data[:8] == [0xF0, 0x7E, 0x7F, 0x06, 0x02, 0x00, 0x01, 0x0C]:
        family = (data[8], data[9])
        member = (data[10], data[11])
        fw_version = format_firmware(family, data)

        model_name, patch_family = LINE6_MODELS.get(
            (family, member),
            (f"Unknown Line 6 (Fam:{family[0]:02X}{family[1]:02X} Mem:{member[0]:02X}{member[1]:02X})", None),
        )
        legacy_id = 0x02 if "Bass POD" in model_name and "xt" not in model_name else 0x01
        sysex_id = DEVICES.get(patch_family, {}).get("id")

        connected_pod["firmware"] = fw_version
        connected_pod["legacy_id"] = legacy_id
        connected_pod["family"] = patch_family
        connected_pod["sysex_id"] = sysex_id
        connected_pod["model"] = model_name
        connected_pod["detected"] = True

        print(f"✅ Detected: {model_name} (v{fw_version})")
