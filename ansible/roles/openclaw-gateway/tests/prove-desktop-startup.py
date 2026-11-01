#!/usr/bin/env python3
"""Fresh XFCE integration proof, not a managed-VNC or viewer paint test.

Uses existing packages only, temporary HOME, Xvfb-selected display, private D-Bus.
--stock-priority is a negative control: it MUST fail the <1s startup contract.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

ROLE = Path(__file__).resolve().parents[1]


def processes(home):
    found = {}
    marker = ('HOME=' + str(home)).encode()
    for proc in Path('/proc').iterdir():
        try:
            if not proc.name.isdigit() or proc.stat().st_uid != os.getuid():
                continue
            if marker not in (proc / 'environ').read_bytes().split(b'\0'):
                continue
            found[int(proc.name)] = ((proc / 'comm').read_text().strip(), int((proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]))
        except OSError:
            continue
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stock-priority', action='store_true')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='golden-startup-proof-') as directory:
        home = Path(directory)
        runtime = home / 'runtime'
        runtime.mkdir(mode=0o700)
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / '.config'),
                   XDG_DATA_HOME=str(home / '.local/share'), XDG_CACHE_HOME=str(home / '.cache'),
                   XDG_RUNTIME_DIR=str(runtime))
        for key in ('DISPLAY', 'DBUS_SESSION_BUS_ADDRESS', 'SESSION_MANAGER', 'GSETTINGS_BACKEND', 'DCONF_PROFILE'):
            env.pop(key, None)
        children = []
        with (home / 'session.log').open('w+') as log:
            try:
                subprocess.run(['python3', str(ROLE / 'files/desktop-layout.py'), '--apply', '--wallpaper',
                                str(ROLE / 'files/desktop/mountains.jpg')], env=env, check=True, stdout=log, stderr=log)
                if args.stock_priority:
                    path = home / '.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-session.xml'
                    tree = ET.parse(path)
                    tree.find("./property[@name='sessions']/property[@name='Failsafe']/property[@name='Client4_Priority']").set('value', '35')
                    tree.write(path)
                read_fd, write_fd = os.pipe()
                x = subprocess.Popen(['Xvfb', '-displayfd', str(write_fd), '-screen', '0', '1920x1080x24', '-nolisten', 'tcp'],
                                     env=env, stdout=log, stderr=log, pass_fds=(write_fd,), start_new_session=True)
                children.append(x)
                os.close(write_fd)
                with os.fdopen(read_fd) as reader:
                    display = reader.readline().strip()
                assert display.isdigit(), 'Xvfb did not allocate a display'
                env['DISPLAY'] = ':' + display
                session = subprocess.Popen(['dbus-run-session', '--', 'xfce4-session', '--disable-tcp'],
                                           env=env, stdout=log, stderr=log, start_new_session=True)
                children.append(session)
                deadline = time.monotonic() + 25
                while time.monotonic() < deadline:
                    observed = processes(home)
                    names = {name: ticks for name, ticks in observed.values()}
                    if all(name in names for name in ('plank', 'xfdesktop')):
                        break
                    if session.poll() is not None:
                        raise RuntimeError('XFCE exited before its components started')
                    time.sleep(0.05)
                assert all(name in names for name in ('plank', 'xfdesktop')), names
                assert sum(name == 'plank' for name, _ in observed.values()) == 1, observed
                assert 'xfce4-panel' not in names, observed
                gap = abs(names['xfdesktop'] - names['plank']) / os.sysconf('SC_CLK_TCK')
                print(json.dumps({'stock_priority_control': args.stock_priority, 'display': env['DISPLAY'],
                                  'process_start_gap_seconds': gap, 'first_paint_measured': False,
                                  'plank_count': 1, 'panel_running': False}), flush=True)
                assert gap < 1, 'Wallpaper/dock process-start gap is not below one second'
            except Exception:
                log.flush()
                log.seek(0)
                print(log.read()[-5000:])
                raise
            finally:
                # Only processes carrying this temporary HOME are ours. XFCE
                # daemons may leave the initial process group; join their cleanup.
                for pid in processes(home):
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                for child in reversed(children):
                    try:
                        child.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait()


if __name__ == '__main__':
    main()
