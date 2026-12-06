# mididings_appliance
**A mididings PODxt Patch Extractor & Router appliance running on a minimal headless Debian install on AMD Thin Client Hardware.**
**A NiceGUI GUI which shows up in your web browser.**

## appliancePlus New Feature Patch Save and Restore. Details & Screenshot below [Go to Real Cool Heading section](#real-cool-heading)

My use case is to use mididings to initiate and decode Line 6 PODxt Patch Dumps and route selected CCs to a [Paint Audio](https://paintaudio.com/) Midi Captain foot
controller running [Midi Captain MAX](https://github.com/MC-Music-Workshop/midi-captain-max) firmware.
**The Midi Captain LED's & Switches synchronised with PODxt and [pod-ui](https://github.com/arteme/pod-ui) when the Patch is changed.**

I decided to use a dedicated headless Linux box because I'm using Windows for my setup and mididings is only available on Linux.
I run [pod-ui](https://github.com/arteme/pod-ui) on Windows 11 (my DAW and everything else is on W11) and connect to the Linux box with rtp-midi over my LAN. I run the appliance.py script as a systemd service.

I use different mididings scenes to setup the routing and decoding depending on how things are connected. (The PODxt output on USB echoes CC and PC messages but not on DIN)

Re Hardware: The PODxt and the Midi Captain midi can both connect via USB or 5 pin DIN. I prefer to use 5 PIN din and so in my case I have added a USB Midi interface (CME H4MIDI).
Its not really necessary but one of my PODxt's has a faulty USB port.

The USB setup is neat because it powers the MIDI Captain footswitch.

And of course [Midi Captain MAX](https://github.com/MC-Music-Workshop/midi-captain-max) firmware is awsome.

**Control PODxt** with [MIDI Captain Max config file - works with MCM v1.16.0-beta.1 firmware](https://github.com/M1DHB/mididings_appliance/blob/main/config.json)

**Hardware** [Detailed steps for setting up the thin client, installing mididings under uv and details of the hardware.](https://github.com/M1DHB/mididings_appliance/blob/main/mididings_appliance_setup.txt)

Clean [appliance.py](https://github.com/M1DHB/mididings_appliance/blob/main/appliance.py) code.

The [applianceDebug.py](https://github.com/M1DHB/mididings_appliance/blob/main/applianceDebug.py) file is a very rough working version. It's not tidy at all and has debug bits left in.
It might be a useful framework for other mididings applications.

Of course you can run the script directly on a [Linux machine](https://github.com/M1DHB/mididings_appliance/blob/main/DingsLinux.png). 

There are some small niggles but this works OK for me.
You can add more mididings scenes and routings to suit your own setup. The comments in the script help with this.

# I had lots of assistance:

The Line 6 PODxt patch dump decoding came from Arteme, see : [pod-ui Patch Data](https://github.com/arteme/pod-ui/issues/83)

Stefets helped me get mididings working, see:  [mididings minimal install](https://github.com/mididings/mididings/issues/43)

# Thanks to you both.

Google helped me untangle my rubbish Python code :)


I have a GUI using [NiceGUI](https://nicegui.io/) to control mididings scenes and also switch Midi Captain Pages.

#Real Cool Heading

<img width="406" height="810" alt="Screenshot 2026-11-29 204752" src="https://github.com/user-attachments/assets/1c77bd59-f3a9-4eb5-a5bf-373ec91fee48" />
