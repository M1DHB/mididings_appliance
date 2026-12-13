# `rtpmidid` Large SysEx Patch & Build Procedure (Debian)

This procedure patches `rtpmidid` on Debian to increase `MAX_SYSEX_SEGMENT_DATA` from `256` bytes to `8192` bytes. This prevents multi-kilobyte SysEx dumps (such as the ~5.4 KB Line 6 POD 2.0 bank dump) from being split into 256-byte segments that Windows `rtpMIDI` / `pod-ui` fail to reassemble.

---

## 1. Install Build Dependencies

Install the required compiler tools and development headers:

```bash
sudo apt update
sudo apt install -y git cmake g++ libavahi-client-dev libasound2-dev libfmt-dev
```

## 2. Clone the Repository

```bash
git clone https://github.com/davidmoreno/rtpmidid.git
cd rtpmidid
```

## 3. Patch the SysEx Segment Buffer Limit

Increase `MAX_SYSEX_SEGMENT_DATA` from `256` to `8192` in `src/aseq.cpp`:

```bash
sed -i 's/constexpr size_t MAX_SYSEX_SEGMENT_DATA = 256;/constexpr size_t MAX_SYSEX_SEGMENT_DATA = 8192;/' src/aseq.cpp
```

*(Optional)* Verify the change:

```bash
grep -n "MAX_SYSEX_SEGMENT_DATA" src/aseq.cpp
```

## 4. Compile `rtpmidid`

```bash
mkdir -p build && cd build
cmake ..
make -j$(nproc)
```

## 5. Back Up and Replace the Existing Binary

Stop the running `rtpmidid` process, back up the original binary, and copy the newly compiled binary into `/usr/bin/rtpmidid`:

```bash
sudo systemctl stop rtpmidid 2>/dev/null || pkill -x rtpmidid
sudo cp /usr/bin/rtpmidid /usr/bin/rtpmidid.bak
sudo cp ./src/rtpmidid /usr/bin/rtpmidid
```

*(Note: Depending on the repository version, the compiled binary will be located at `./src/rtpmidid` or `./rtpmidid`.)*

## 6. Verify Timestamp & Hold Package Against `apt` Upgrades

Confirm the updated modification timestamp and lock the Debian package so `sudo apt upgrade` does not overwrite your patched binary:

```bash
stat /usr/bin/rtpmidid
sudo apt-mark hold rtpmidid
```

## 7. Restart `rtpmidid`

```bash
sudo systemctl start rtpmidid
```

*(Or relaunch `rtpmidid` via your custom startup script/service.)*
