#!/usr/bin/env python3
"""GNOME AppIndicator to flip X Forge USB devices between Linux and win11-gpu."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import AyatanaAppIndicator3, GLib, Gtk  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin" / "xforge-usb-switch"
ICON_SVG = ROOT / "icons" / "xforge-usb-switch.svg"
CACHE_DIR = Path.home() / ".cache" / "xforge-usb-switch"
ICON_PNG = CACHE_DIR / "xforge-usb-switch.png"
REFRESH_SECONDS = 8


def ensure_icon() -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if ICON_PNG.exists():
        return str(ICON_PNG)
    if ICON_SVG.exists():
        try:
            from gi.repository import GdkPixbuf

            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICON_SVG), 64, 64)
            pixbuf.savev(str(ICON_PNG), "png", [], [])
            return str(ICON_PNG)
        except Exception:
            pass
    return "drive-harddisk-usb"


def run_switch(*args: str) -> subprocess.CompletedProcess[str]:
    # stderr stays separate so a shell warning can't corrupt `status --json`.
    return subprocess.run(
        [str(SCRIPT), *args],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=Path.home(),
    )


def load_status() -> dict:
    result = run_switch("status", "--json")
    if result.returncode != 0:
        return {
            "domain": {"name": "win11-gpu", "state": "error"},
            "keep": [],
            "switchable": [],
            "counts": {"windows": 0, "linux": 0, "keep": 0},
            "error": (result.stderr or result.stdout or "status failed").strip(),
        }
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {
            "domain": {"name": "win11-gpu", "state": "error"},
            "keep": [],
            "switchable": [],
            "counts": {"windows": 0, "linux": 0, "keep": 0},
            "error": "bad status json",
        }
    return data


def notify(title: str, body: str) -> None:
    if shutil.which("notify-send"):
        subprocess.run(
            ["notify-send", "--app-name=X Forge USB", "-i", ensure_icon(), title, body],
            check=False,
        )


class UsbTray:
    """Menu items are built once and updated in place.

    Rebuilding the Gtk.Menu on every refresh gave every item a new dbusmenu id
    every 8 s; a click on an id GNOME still had open went nowhere, and a row's
    captured owner could be stale, so a flip back could silently not happen.
    Rows are keyed by port and the direction is decided from fresh status at
    click time.
    """

    def __init__(self) -> None:
        self.indicator = AyatanaAppIndicator3.Indicator.new(
            "xforge-usb-switch",
            ensure_icon(),
            AyatanaAppIndicator3.IndicatorCategory.HARDWARE,
        )
        self.indicator.set_status(AyatanaAppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_title("X Forge USB")
        self.busy: set[str] = set()
        self.menu = Gtk.Menu()

        self.header = self._static("")
        self.error = self._static("")
        self.menu.append(Gtk.SeparatorMenuItem())
        self.to_windows = self._action("Send switchable → Windows", self.on_all, "to-windows")
        self.to_linux = self._action("Send switchable → Linux", self.on_all, "to-linux")
        self.menu.append(Gtk.SeparatorMenuItem())
        self._static("Linux recovery (5-4 / 5-5)")
        self.keep_rows: dict[str, Gtk.MenuItem] = {}
        self.keep_anchor = Gtk.SeparatorMenuItem()
        self.menu.append(self.keep_anchor)
        self._static("Switchable — click to flip")
        self.switch_rows: dict[str, Gtk.MenuItem] = {}
        self.switch_anchor = Gtk.SeparatorMenuItem()
        self.menu.append(self.switch_anchor)
        self._action("Refresh", lambda *_: self.refresh())
        self._action("Quit", lambda *_: Gtk.main_quit())

        self.indicator.set_menu(self.menu)
        self.refresh()
        GLib.timeout_add_seconds(REFRESH_SECONDS, self.on_timer)

    def _static(self, label: str) -> Gtk.MenuItem:
        item = Gtk.MenuItem(label=label)
        item.set_sensitive(False)
        self.menu.append(item)
        return item

    def _action(self, label: str, handler, *args) -> Gtk.MenuItem:
        item = Gtk.MenuItem(label=label)
        item.connect("activate", handler, *args)
        self.menu.append(item)
        return item

    def _sync_rows(self, rows: dict[str, Gtk.MenuItem], anchor: Gtk.MenuItem,
                   wanted: list[str], make) -> None:
        for key in [k for k in rows if k not in wanted]:
            self.menu.remove(rows.pop(key))
        for key in wanted:
            if key not in rows:
                rows[key] = make(key)
                self.menu.insert(rows[key], self.menu.get_children().index(anchor))

    def on_timer(self) -> bool:
        self.refresh()
        return True

    def refresh(self) -> None:
        status = load_status()
        domain = status.get("domain") or {}
        counts = status.get("counts") or {}
        state = domain.get("state") or "absent"
        running = state == "running"
        windows = int(counts.get("windows") or 0)
        linux = int(counts.get("linux") or 0)
        pending = int(counts.get("pending") or 0)

        if self.busy or pending:
            label = "USB · switching…"
        elif running and windows and not linux:
            label = f"USB · Windows ({windows})"
        elif running and linux and not windows:
            label = f"USB · Linux ({linux})"
        elif running:
            label = f"USB · mixed {windows}W/{linux}L"
        else:
            label = f"USB · {state}"
        self.indicator.set_label(label, "X Forge USB")

        self.header.set_label(f"win11-gpu is {state}")
        err = str(status.get("error") or "")[:80]
        self.error.set_label(err)
        self.error.set_visible(bool(err))
        self.to_windows.set_sensitive(running and not self.busy)
        self.to_linux.set_sensitive(running and not self.busy)

        keep = {i.get("port") or "?": i for i in status.get("keep") or []}
        self._sync_rows(self.keep_rows, self.keep_anchor, list(keep), self._keep_row)
        for port, item in keep.items():
            self.keep_rows[port].set_label(f"  {port}  {item.get('name') or 'empty'}")

        devices = {i.get("port"): i for i in status.get("switchable") or [] if i.get("port")}
        self._sync_rows(self.switch_rows, self.switch_anchor, list(devices), self._switch_row)
        for port, item in devices.items():
            owner = item.get("owner") or "linux"
            busy = port in self.busy or "*" in self.busy or owner == "pending"
            mark = "switching…" if busy else ("Windows" if owner == "windows" else "Linux")
            row = self.switch_rows[port]
            row.set_label(f"  {item.get('name') or item.get('id')}  [{mark}]")
            row.set_sensitive(running and not busy)
        self.menu.show_all()
        self.error.set_visible(bool(err))

    def _keep_row(self, _port: str) -> Gtk.MenuItem:
        item = Gtk.MenuItem(label="")
        item.set_sensitive(False)
        return item

    def _switch_row(self, port: str) -> Gtk.MenuItem:
        item = Gtk.MenuItem(label="")
        item.connect("activate", self.on_one, port)
        return item

    # Switches run off the GTK thread; the CLI returns only once the host
    # kernel confirms the side, so the row shows "switching…" until then.
    def start_switch(self, key: str, args: list[str], ok_title: str) -> None:
        self.busy.add(key)
        self.refresh()

        def work() -> None:
            result = run_switch(*args)
            GLib.idle_add(self.finish_switch, key, result, ok_title)

        threading.Thread(target=work, daemon=True).start()

    def finish_switch(self, key: str, result: subprocess.CompletedProcess[str], ok_title: str) -> bool:
        self.busy.discard(key)
        out = (result.stdout or "").strip()
        if result.returncode == 0:
            notify(ok_title, out or "done")
        else:
            notify("USB switch failed", ((result.stderr or "") + out).strip() or "error")
        self.refresh()
        return False

    def on_all(self, _item: Gtk.MenuItem, command: str) -> None:
        side = "Windows" if command == "to-windows" else "Linux"
        self.start_switch("*", [command, "--switchable"], f"USB → {side}")

    def on_one(self, _item: Gtk.MenuItem, port: str) -> None:
        if port in self.busy or "*" in self.busy:
            return
        device = next((i for i in load_status().get("switchable") or [] if i.get("port") == port), None)
        if device is None or device.get("owner") == "pending":
            self.refresh()
            return
        command = "to-linux" if device.get("owner") == "windows" else "to-windows"
        side = "Linux" if command == "to-linux" else "Windows"
        self.start_switch(port, [command, port], f"{device.get('name') or port} → {side}")


def main() -> int:
    if not SCRIPT.exists():
        sys.stderr.write(f"missing {SCRIPT}\n")
        return 1
    os.environ.setdefault("GDK_BACKEND", "x11")
    # Don't keep whatever directory launched us (it may be a removed worktree).
    os.chdir(Path.home())
    UsbTray()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
