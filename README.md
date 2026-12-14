# mididings_appliance
**A mididings PODxt Patch Extractor & Router appliance running on a minimal headless Debian install on AMD Thin Client Hardware.**
**A NiceGUI GUI which shows up in your web browser.**

## [appliancePlus.py](https://github.com/M1DHB/mididings_appliance/tree/main#applianceplus) Features - PODxt, Bass PODxt & POD 2.0 - Patch Save and Restore.

My use case is to use mididings to initiate and decode Line 6 PODxt Patch Dumps and route selected CCs to a [Paint Audio](https://paintaudio.com/) Midi Captain foot
controller running [Midi Captain MAX](https://github.com/MC-Music-Workshop/midi-captain-max) firmware.
**The Midi Captain LED's & Switches are synchronised with PODxt and [pod-ui](https://github.com/arteme/pod-ui) when the Patch is changed.**

I decided to use a dedicated headless Linux box because I'm using Windows for my setup and mididings is only available on Linux.
I run [pod-ui](https://github.com/arteme/pod-ui) on Windows 11 (my DAW and everything else is on W11) and connect to the Linux box with rtp-midi over my LAN. (see note on rtpmidi)I run the appliance.py script as a systemd service.

I use different mididings scenes to setup the routing and decoding depending on how things are connected. (The PODxt output on USB echoes CC and PC messages but not on DIN)

Re Hardware: The PODxt and the Midi Captain midi can both connect via USB or 5 pin DIN. I prefer to use 5 PIN din and so in my case I have added a USB Midi interface (CME H4MIDI).
Its not really necessary but one of my PODxt's has a faulty USB port.

The USB setup is neat because it powers the MIDI Captain footswitch.

And of course [Midi Captain MAX](https://github.com/MC-Music-Workshop/midi-captain-max) firmware is awsome.

**Control PODxt Bass PODxt & POD 2.0** with **Midi Captain Max:**  [std 10 config file](https://github.com/M1DHB/mididings_appliance/blob/main/docs/std10-W-B17-PODxt-POD2-8P.json)

**Hardware:** [Detailed steps for setting up the thin client, installing mididings under uv and details of the hardware.](https://github.com/M1DHB/mididings_appliance/blob/main/docs/mididings_appliance_setup.txt)

**Pod-ui over rtpmidi:** For my setup I run pod-ui on Windows 11 and my PODS and Midi Captain are connected to my Debian box running this appliance script. I use [davidmoreno's rtpmidid](https://github.com/davidmoreno/rtpmidid). On the Windows machine I use [tobias-erichsen's rtpMIDI](https://www.tobias-erichsen.de/software/rtpmidi.html)

pod-ui dowmloads all the patches as a series of midi SySex dumps. This works fine over rtpmidi for PODxt but not for POD 2.0. The 2.0 patches come down in one big dump. I patched rtpmidid to fix this [see Large SysEx Patch & Build Procedure](https://github.com/M1DHB/mididings_appliance/blob/main/docs/rtpmidid-sysex-patch-procedure.md).

**Linux workstation or Laptop:** Alternatively you can run everything on your [Linux machine](https://github.com/M1DHB/mididings_appliance/blob/main/docs/DingsLinux.png) (like a normal person) or connect to pod-ui via midi DIN.

**Routing & Scenes:**  You can add more mididings scenes and routings to suit your own setup. It's fiddly but the comments in the script help with this.

Original Version 1 script [appliance.py](https://github.com/M1DHB/mididings_appliance/blob/main/version-1/appliance.py) code.

# I had lots of assistance:

The Line 6 PODxt patch dump decoding came from Arteme, see : [pod-ui Patch Data](https://github.com/arteme/pod-ui/issues/83)

Stefets helped me get mididings working, see:  [mididings minimal install](https://github.com/mididings/mididings/issues/43)

# Thanks to you both.

Google helped me untangle my rubbish Python code :)


I have a GUI using [NiceGUI](https://nicegui.io/) to control mididings scenes and also switch Midi Captain Pages.

## AppliancePlus

The [appliancePlus.py](https://github.com/M1DHB/mididings_appliance/releases) Version works with POD 2.0, PODxt & (probably Bass PODxt)

**Midi Device Status:**

**Mididings Scene Control:** Handles routing and remembers the last scene selected after restart. Detects connected POD type.

**Midi Captain Page Jump Control:** Switches Midi Captain Max Pages - Footswitch button (10) sends CC Page Jump to the appliancePlus which echo's this back to the MC, changes the page and refreshes MC LEDs See [std 10 config file](https://github.com/M1DHB/mididings_appliance/blob/main/docs/config.json])

**Tap Tempo Control:** Sets POD Tap Tempo numerically. 

**POD Patch Archive (Manual Backup & Restore):** Provides a basic Patch Save/Restore functionality. Patch Data saved as a .syx file paired with a .json file. 
(The Google AI contributed most of this part of the code.)

<img width="730" height="1080" alt="NiceDingsP1" src="https://github.com/user-attachments/assets/a196d9c6-b1da-4550-ba16-53ddae694423" />
<img width="724" height="1080" alt="NiceDingsP2" src="https://github.com/user-attachments/assets/b2210879-3247-4b1b-93b5-e0e594cf0920" />

## appliancePlus.py Restore Process Notes
**How the Restore Process Works Step-by-Step**

1. Transmission to the Active Edit Buffer. When you click Load in NiceGUI, mididings transmits the .syx bytes to out2pod. The PODxt immediately loads those parameters into its live RAM Edit Buffer, updates the LCD screen with the restored patch name, and changes your active sound right away—without overwriting whatever preset is stored underneath in flash memory.
2. Temporary State (Safe for Auditioning). While the tone sits in the Edit Buffer, you can play it, tweak knobs, or load different archived .syx patches one after another to audition them. However, if you turn the Select knob, send a MIDI Program Change, or power off the PODxt before saving, the restored tone is discarded and the slot reverts to what was originally saved there.
3. Permanent Flash Save on the Hardware. To write the restored tone permanently into one of the PODxt's 128 memory slots (01A–32D):
- Select the destination slot first (or pick it during the save prompt) so you don't accidentally overwrite a preset you want to keep.
- Press the Save button once on the PODxt front panel to enter the Save screen (you can turn Select here if you want to change the target bank/channel slot, or Effect Tweak to rename it).
- Press Save a second time to commit the Edit Buffer to permanent flash memory.

## The POD-UI - AppliancePlus combination :) ##
<img width="1920" height="1080" alt="BothW11" src="https://github.com/user-attachments/assets/4f91e53f-43b9-4f77-8ca0-dae22cff89d8" />



