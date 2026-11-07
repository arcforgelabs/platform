# X Forge audio routing

WirePlumber 0.4 (Lua config) rules for X Forge's default audio devices, and a udev fix for USB audio hotplug.

```bash
~/repos/platform/scripts/workstation/xforge-audio/install.sh            # user config
~/repos/platform/scripts/workstation/xforge-audio/install.sh --system   # + udev rule (sudo)
```

`install.sh` copies the rules into `~/.config/wireplumber/{main,bluetooth}.lua.d/`, removes the old `audio-auto-switch` service and script, and restarts WirePlumber. Re-run it after pulling changes. Add `--reset-defaults` once to forget stale configured defaults.

## How the default is chosen

WirePlumber ranks candidate nodes in this order:

1. The configured default, which is what you last picked in GNOME Sound or with `wpctl set-default`.
2. Up to 16 previously configured defaults, most recent first.
3. The highest `priority.session`.

This directory only sets step 3, so a manual choice sticks, and the rules decide only when the device you chose is absent.

| | priority.session |
|---|---|
| **Output** | |
| `bluez_output.*` (AirPods Pro) | 3000 |
| RIG 800HX | 2800 |
| Scarlett Solo (Linux only when the VM is off) | 2600 |
| Onboard HDA `6c:00.6` (only with a jack plugged) | 2400 |
| Rembrandt HDMI → G34WQC | 2200 |
| **Input** | |
| Antlion Wireless Microphone | 3000 |
| RIG 800HX | 2800 |
| Scarlett Solo | 2600 |
| USB 2.0 Camera | 2400 |
| Onboard HDA mic | 2200 |
| `bluez_input.*` | 500 (never auto-picked; recording drops the headset to HFP) |

Devices on Windows are simply absent. Unlisted devices keep WirePlumber's own values, which are about 700–2000.

## Hotplug fix

PipeWire 1.0.5's ALSA udev monitor marks a card that has no PCM devices as "ignored". It then skips that card's remove event, so the stale entry keeps the card number. The KOMPLETE KONTROL S49 MK2 is MIDI-only, so it creates exactly that kind of card. The next real audio card that reuses the number is silently dropped. For example, the Antlion after `xforge-usb-switch to-linux`. Upstream fixed this in `88cbe242` (Feb 2026).

To reproduce on a WirePlumber that has not been patched:

1. Move the Antlion to Windows.
2. Move KK to Linux. It takes card 2, and WirePlumber logs `ALSA card 2 unavailable ... it is ignored`.
3. Move KK back to Windows.
4. Move the Antlion to Linux. Card 2 exists, but there is no PipeWire device.

The fix is `udev/89-xforge-pcmless-sound-acp-ignore.rules`. It sets `ACP_IGNORE=1` on PCM-less cards, so PipeWire never records them. MIDI still works through the ALSA seq bridge.

As a backstop, `xforge-usb-switch to-linux` checks that a device with a USB audio streaming interface has its ALSA card in PipeWire within 5 s. If the card is missing, it restarts WirePlumber and logs that:

```bash
journalctl -t xforge-usb-switch
```
