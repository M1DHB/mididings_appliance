import mididings.engine as engine
import mididings.event as event

LINE6_MODELS = {
    ((0x00, 0x00), (0x00, 0x01)): "POD / POD 2.0 / POD Pro",
    ((0x00, 0x00), (0x01, 0x00)): "POD / POD 2.0 / POD Pro",
    ((0x00, 0x00), (0x00, 0x03)): "POD 2.0",                  # Verified (v2.5x FBV hardware rev)
    ((0x00, 0x00), (0x00, 0x02)): "Bass POD / Bass POD Pro",
    ((0x00, 0x00), (0x02, 0x00)): "Bass POD / Bass POD Pro",
    ((0x00, 0x00), (0x00, 0x04)): "Floor POD",
    ((0x00, 0x00), (0x00, 0x05)): "Floor POD Plus",
    ((0x03, 0x00), (0x02, 0x00)): "PODxt",                    # Verified (Bean)
    ((0x03, 0x00), (0x00, 0x00)): "PODxt Pro / Live",
    ((0x03, 0x00), (0x01, 0x00)): "PODxt Pro / Live",
    ((0x03, 0x00), (0x03, 0x00)): "Bass PODxt",
    ((0x03, 0x00), (0x04, 0x00)): "Bass PODxt Pro",
    ((0x03, 0x00), (0x05, 0x00)): "Bass PODxt Live",
    ((0x03, 0x00), (0x06, 0x00)): "Pocket POD",
}

def format_firmware(family, data):
    if family == (0x03, 0x00):
        # PODxt series sends raw integer bytes: [00, major, 00, minor] -> "3.01"
        return f"{data[13]}.{data[15]:02d}"
    else:
        # Legacy POD 2.0 sends ASCII digits: "0254" -> "2.54"
        raw = "".join(chr(b) for b in data[12:16])
        if raw.isdigit() and len(raw) == 4:
            return f"{int(raw[:2])}.{raw[2:]}"
        return raw

# Global state accessible anywhere in your app (e.g., FastAPI endpoints, UI, etc.)
connected_pod = {
    "detected": False,
    "model": None,
    "firmware": None,
    "legacy_id": None,
}

def reset_pod_state():
    """Call this if the MIDI port disconnects so stale device info isn't kept."""
    connected_pod.update({
        "detected": False,
        "model": None,
        "firmware": None,
        "legacy_id": None,
    })

def send_pod_inquiry(out_port=2):
    """Call this from any thread or asyncio task once mididings is running."""
    inquiry = [0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7]
    engine.output_event(event.SysExEvent(out_port, inquiry))

def handle_sysex_reply(ev):
    """Mididings Call() handler that updates connected_pod in-place."""
    data = list(ev.sysex)
    if len(data) >= 17 and data[:8] == [0xF0, 0x7E, 0x7F, 0x06, 0x02, 0x00, 0x01, 0x0C]:
        family = (data[8], data[9])
        member = (data[10], data[11])
        fw_version = format_firmware(family, data)  # <-- Uses your helper function now

        model_name = LINE6_MODELS.get(
            (family, member),
            f"Unknown Line 6 (Fam:{family[0]:02X}{family[1]:02X} Mem:{member[0]:02X}{member[1]:02X})"
        )
        legacy_id = 0x02 if "Bass POD" in model_name and "xt" not in model_name else 0x01

        connected_pod.update({
            "detected": True,
            "model": model_name,
            "firmware": fw_version,
            "legacy_id": legacy_id,
        })
        print(f"✅ Detected: {model_name} (v{fw_version})")
