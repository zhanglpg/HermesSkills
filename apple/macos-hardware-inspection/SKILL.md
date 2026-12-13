---
name: macos-hardware-inspection
description: Use when probing a Mac's display, USB, audio, or wake state.
version: 1.1.0
author: Hermes Agent
license: MIT
platforms: [macos]
metadata:
  hermes:
    tags: [macos, hardware, display, usb, audio, system-profiler]
    category: apple
    related_skills: [macos-computer-use]
---

# macOS Hardware Inspection

Answer "what display is this / what is plugged into it / why is there no
microphone" from the OS itself. Every probe here is read-only and needs no
installs — never guess a model number from a marketing name when the EDID
and the USB plane will tell you exactly what the machine sees.

## When to Use

- "What monitor is this / what model did I buy?" — identify it from EDID
  rather than from the name macOS puts in Displays.
- "Can I plug X into this monitor?" (mic, headset, hub, dock) — decide it from
  the jack and port spec plus what the monitor's own hub enumerates.
- "Why is there no microphone / no audio input?" — count CoreAudio streams
  before blaming a device.
- "It won't wake from the keyboard / it keeps waking up by itself" — read the
  sleep/wake history before touching hardware (see Sleep and wake forensics).
- Any question whose answer must be what the machine actually has, not what the
  product box claims.

## Procedure

1. **Identify the display.** `system_profiler SPDisplaysDataType -json` carries
   what the EDID does. Fields that matter per display:
   `_name`, `_spdisplays_display-vendor-id`, `_spdisplays_display-product-id`,
   `_spdisplays_display-week/-year`, `_spdisplays_pixels` (panel resolution),
   `spdisplays_resolution` (the HiDPI mode actually driving it), and
   `spdisplays_pixelresolution` (a hint at the panel class, e.g. `5k-uhgplus`).
2. **Decode the vendor id** to the EDID PNP id: three 5-bit letters, MSB first
   (`0x1e6d` → GSM = LG Display). The product id does *not* name the model by
   itself — constrain with panel resolution × inch class (218 PPI at
   5120×2880 is a 27"), the branding string, and the build year, then confirm
   on the vendor's spec page. **The port list on that page is usually the real
   answer** to the question being asked.
3. **Map peripherals to the display.** `ioreg -p IOUSB -w0` prints the IOUSB
   plane as a tree. A monitor's internal hub shows as a `USB2.1 Hub` /
   `USB3.x Hub` node with brand-named children (`<Brand> Monitor Controls`,
   `<Brand> Monitor Headset MIC`). Their presence proves the display's
   upstream USB data path is live — which is what decides whether a peripheral
   plugged into the monitor reaches the Mac.
4. **Enumerate real audio capability.** Run `scripts/audio_io_devices.py`. It
   prints every CoreAudio device with its input/output stream counts. Zero
   devices with `in>0` means this Mac cannot capture audio at all right now,
   regardless of what hardware appears to be attached.

## Display modes, scaling, and link capability

Use for "why is it showing 2560", "how do I get 5K back", "why only 60Hz",
"which port can drive this panel".

1. **Read the mode pair, not one number.** `system_profiler SPDisplaysDataType`
   prints `Resolution: 5120 x 2880` (framebuffer actually scanned out) and
   `UI Looks like: 2560 x 1440 @ 60Hz` (logical point size). A 2:1 ratio *is*
   HiDPI Retina: the panel is driven at full native resolution and the UI is
   drawn at half the point count. Never call that "scaled down" or offer to
   "restore 5K" — the render is already 5K; only the layout is 2560.
2. **Enumerate every timing the OS will offer** with `scripts/display_modes.sh`.
   `system_profiler` reports only the active mode; `CGDisplayCopyAllDisplayModes`
   returns the full list with points, backing pixels and refresh rate. The gap
   between the script's `MAX 5K REFRESH` and the panel's spec is the link or
   display-engine budget — that is the number to explain.
3. **Get the Mac's ceiling from the per-chip spec page before touching cables.**
   Apple's "How many displays can be connected to <model>" article is per chip
   bin, and base vs Pro bins differ in port generation *and* display engine.
   Mac mini M6: three Thunderbolt 4 plus HDMI, single display up to 5K@120;
   the M5 Pro bin has Thunderbolt 5. The front USB-C ports on that chassis are
   data-only — Apple does not list them as display outputs.
4. **Then suspect the sink.** A monitor's USB-C input can negotiate DisplayPort
   1.4 Alt Mode only while its dedicated DP and HDMI inputs do UHBR / HDMI 2.1.
   Same Mac port, different cable, different link rate. Prove it by moving the
   cable and re-running the script, not by re-reading the Mac's specs.
5. **Offer the practical ladder, not the theoretical maximum.** System Settings
   only exposes "looks like" steps; a true 1:1 mode on a high-PPI panel makes
   the UI half-size and needs BetterDisplay/SwitchResX. When the ask is "more
   space", the answer is the next HiDPI step (e.g. 3200×1800 on a 5K 27"),
   not a 1:1 mode.

## Bluetooth peripheral discovery

A powered-on peripheral is not a discoverable one: most mice and keyboards
only advertise while held in pairing mode, and a device already paired to
another host reconnects there instead of advertising.

1. **Read the settings pane's device list.** System Settings → Bluetooth
   grows a "Nearby Devices" section only while something is advertising —
   its absence is evidence, not a slow load. The AX tree lists every known
   device with its state (`Connected - 100%`, `Not Connected`).
2. **`system_profiler SPBluetoothDataType` lists paired and connected
   devices, never discoverable ones.** An empty `Not Connected` list is not
   evidence that nothing is in range.
3. **`blueutil --inquiry` is a classic BR/EDR inquiry.** BLE HID (HID over
   GATT, service `0x1812`) peripherals are invisible to it, so an empty
   result proves nothing about a modern mouse. Confirm the stack is looking
   for BLE HID by the `UUIDs: 0x1812` field in the bluetoothd scan line.
4. **Ask what the device is paired to before blaming the Mac.** Unpair it on
   the old host, or hold the pairing button 3–5 s until the LED flashes
   fast, then re-read the pane.

## Sleep and wake forensics

`pmset -g log` is the ground truth: every Sleep, DarkWake and Wake is logged
with its cause. Run `scripts/power_log_summary.py` for the digest (counts,
wake-reason tally, long gaps, churn interval), then read `pmset -g custom` for
the timers and `pmset -g assertions` for whoever is holding the machine awake.

1. **Separate "never woke" from "woke and slept again".** A `DarkWake` is not
a wake the user can see: the display stays off and input is not delivered. Only
`Wake` (or `DarkWake to FullWake`) is a wake. If the window has no `Wake` line,
nothing woke the machine — there was no failed wake to explain.
2. **Tally wake reasons before naming a culprit.** USB wakes show as
`ATC1_PMGR_USB_WAKEUP` / `ATC2_PMGR_USB_WAKEUP` / `smc.sysState.USB2WakeEvent`;
the Wi-Fi/BT chip shows as `wifibt centauri-*`; timers show as `NUB.SPMI0.SW3`
with `rtc/...`; real input shows as `HID Activity`. A hub or dock is the usual
USB source, not the keyboard.
3. **Check the sleep timer first.** `sleep 1` (one minute) parks the machine in
`Deep Idle` almost permanently, which is exactly the state in which many input
devices cannot wake it — a wake complaint is often a timer problem.
4. **Count the churn.** Repeated `Sleep`/`DarkWake` pairs minutes or seconds
apart mean a device is waking the machine and the idle timer puts it straight
back to sleep. Fix the wake source, not the symptom.

## Pitfalls

- **`ioreg -l | grep IODisplayEDID` is the obvious EDID route and on current
  macOS it commonly returns nothing.** Use the `system_profiler -json` form —
  it still reports vendor id, product id, week/year, and pixel dimensions.
  Don't conclude EDID is unreadable.
- **`system_profiler SPUSBDataType` can print an empty list, valid-looking
  empty JSON included, while USB devices are plainly enumerated.** Cross-check
  with `ioreg -p IOUSB -w0`; devices in the IOUSB plane mean the SPUSB report
  is not evidence of absence.
- **"Process running" is not "window exists".** `pgrep` proves the process;
  app-enumeration APIs can report `windows: []` for every app on the machine.
  Use `lsappinfo find bundleid=<id>` plus the application's own log line for
  window-level proof.
- **Never infer "no microphone" from an output-only listing.** Count input
  streams. A monitor exposing a `… Headset MIC` USB device still produces no
  recording device until something is plugged into its 4-pole jack — the jack
  detection gates the ADC, so the device enumerates with zero input streams.
- **Desktop Macs may have no built-in microphone at all** (Mac mini ships with
  a speaker). Enumerate before asserting the machine can capture audio.
- **Answer a "can I add a mic to this monitor" question from the jack spec,
  not the product name.** `Headphone out: 4-pole (Sound+Mic)` means a
  TRRS/CTIA headset carries mic in on that one connector; a `Mic In` row
  reading `-` means there is no other mic input. Three-pole stereo headphones
  give audio out only.
- **In `pmset -g log` the event name follows the timestamp, not a tab.**
  Filtering on `\t(Sleep|Wake)` matches nothing. Anchor on
  `^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \+\d{4} (Sleep|Wake|DarkWake)`,
  and exclude the `Wake Requests` rows — they start with the word `Wake` and
  otherwise inflate the wake count by one per sleep cycle.
- **A third-party Bluetooth keyboard will not wake an Apple-silicon Mac from
  Deep Idle.** The diagnostic is a wake-reason tally with zero `HID Activity`
  and zero Bluetooth wakes across days — not a battery or pairing problem.
  Recommend a wired USB keyboard into the machine itself, or an Apple keyboard,
  or stop the Mac sleeping at all.
- **A USB-C display's internal hub is a wake source in its own right.**
  `<Brand> Monitor Controls` and `<Brand> Monitor Headset MIC` enumerate under
  the display's hub and can fire `ATC*_PMGR_USB_WAKEUP` hundreds of times a day.
  Disable USB charging / standby power in the monitor's OSD, move the display to
  DisplayPort/HDMI, or unplug the USB data path as a one-night test.
- **Never report "the Mac failed to wake" without the wake line.** Quote the
  `Wake`/`DarkWake` event and its reason; "no Wake entry in the window" is the
  finding, and it points at input, not at the display or the CPU.
- **Wrong subject matter is not a wake problem.** A device that never
  enumerates cannot wake or be woken — check the IOUSB plane first (see
  `system_profiler` pitfall above), then look at power.
- **`UI Looks like` is not the render resolution, and `system_profiler` shows
  only the active mode.** Absence of a 120Hz entry there says nothing about the
  panel and everything about the current link; a 165Hz panel spec does not mean
  the Mac can drive 165. Check both ends before naming a culprit.
- **"No device connected" on every Thunderbolt bus does not prove the
  display is not on a Thunderbolt port.** A sink running DisplayPort Alt Mode
  never enumerates as a Thunderbolt device; the USB-C port's
  `TransportsActive` showing `DisplayPort` is the link evidence. Read the
  transport, not the bus list.
- **Never present a 1:1 native mode as the fix for "it looks scaled".** On a
  218 PPI 27" panel it halves every UI element; the user wants the next HiDPI
  step, not a resolution that makes text unreadable.
- **Quote derived facts, not symptoms.** "A 4-pole jack plus a `Headset MIC`
  device on its internal hub" is verifiable; "it says it supports a mic" is
  not.

## Scripts

- `scripts/audio_io_devices.py` — CoreAudio device list with per-device
  input/output stream counts (ctypes, no dependencies, macOS-only).
- `scripts/usb_tree.py` — compact IOUSB plane tree with vendor/product ids and
  product names.
- `scripts/display_modes.sh` — active mode plus every offered timing with
  points → backing pixels and refresh; prints `MAX 5K REFRESH`. Swift, no deps.
  Run it again after moving a cable to compare ports.
- `scripts/power_log_summary.py` — sleep/wake digest from `pmset -g log`:
  counts, wake-reason tally, long gaps, churn interval. Read-only, stdlib only.

## Reporting

Lead with the answer to the question asked (yes/no, then the mechanism), then
what the OS evidence was. Distinguish what is verifiable now from what needs
the user to plug something in and re-check.

Every probe in this skill is read-only and runs as the agent. Settings changes
that need root (`pmset -a ...`, `systemsetup`, power overrides) are not: test
`sudo -n true` first, and when it fails hand the user the exact commands to run
in their own terminal rather than asking for a password. State what each change
does and the command that re-measures it afterwards.

Quantify, don't characterise: "1497 USB wakes in seven days, 2 HID wakes"
settles a blame question; "the keyboard seems unreliable" does not.
