# X Forge USB Switch

Linux toolbar + CLI to flip USB devices between the X Forge host and the `win11-gpu` Windows guest.

Linux always keeps ports **`5-4`** and **`5-5`**. Everything else is Windows-default and flippable. Keep is port-only: a device moved off those sockets goes to Windows. This does not bounce the 4090 and does not PCI-pass a USB controller.

## Toolbar

GNOME AppIndicator on Ubuntu. Menu:

- Send switchable → Windows
- Send switchable → Linux
- Click one device to flip it
- Recovery sockets listed, never passed

```bash
~/repos/platform/scripts/workstation/xforge-usb-switch/install.sh   # copies a snapshot to ~/.local/share/xforge-usb-switch; re-run after pulling
```

`install.sh` restarts the tray. Needs `python3-gi`, `gir1.2-ayatanaappindicator3-0.1`, `gir1.2-gtk-3.0`, and membership in `libvirt`.

## CLI

```bash
xforge-usb-switch status
xforge-usb-switch to-windows --switchable
xforge-usb-switch to-linux --switchable
xforge-usb-switch to-windows 5-2.3
```

`status --json` / `status --porcelain` feed the tray.

## Replug

libvirt pins a passed device to the USB device number it had at attach time. Unplug and replug gives it a new number, so without help it lands on neither side. `install.sh` enables the `xforge-usb-watch` user service, which runs `xforge-usb-switch reconcile` on every USB add and re-passes the device to Windows. A device replugged into `5-4`/`5-5` stays on Linux. Passed devices are `startupPolicy='optional'`, so a missing or moved device never blocks `win11-gpu` from booting.

```bash
xforge-usb-switch reconcile
journalctl --user -u xforge-usb-watch -f
```
