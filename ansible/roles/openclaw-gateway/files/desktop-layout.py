#!/usr/bin/env python3
"""Seed a service user's desktop once; never run at login or touch live XFCE XML.

Run as the desktop user with HOME set. --check is read-only. --reset explicitly
reapplies owned defaults, preserving unrelated keys and backing up changed files.
"""
import argparse
import configparser
import datetime
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET


def active_session(home):
    for proc in Path('/proc').iterdir():
        try:
            if not proc.name.isdigit() or proc.stat().st_uid != os.getuid():
                continue
            if (proc / 'comm').read_text().strip() not in ('xfce4-session', 'xfconfd', 'dconf-service'):
                continue
            env = (proc / 'environ').read_bytes().split(b'\0')
            if ('HOME=' + str(home)).encode() in env:
                return True
        except (OSError, ProcessLookupError):
            continue
    return False


def ini_text(path, updates):
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.optionxform = str
    cfg.read(path)
    for section, values in updates.items():
        if not cfg.has_section(section):
            cfg.add_section(section)
        cfg[section].update(values)
    from io import StringIO
    out = StringIO()
    cfg.write(out, space_around_delimiters=False)
    return out.getvalue()


def xml_text(path, channel, settings):
    root = ET.parse(path).getroot() if path.exists() else ET.Element('channel', name=channel, version='1.0')
    for key, kind, value in settings:
        node = root
        for part in key.strip('/').split('/'):
            child = node.find("./property[@name='%s']" % part)
            if child is None:
                child = ET.SubElement(node, 'property', name=part, type='empty')
            node = child
        node.set('type', kind)
        node.attrib.pop('value', None)
        for child in list(node):
            node.remove(child)
        if kind == 'array':
            for item in value:
                ET.SubElement(node, 'value', type='string', value=item)
        else:
            node.set('value', str(value))
    ET.indent(root)
    return ET.tostring(root, encoding='unicode') + '\n'


def apply(args):
    home = Path.home().resolve()
    state = home / '.local/state/openclaw-desktop/layout.json'
    previous = json.loads(state.read_text()) if state.exists() else None
    desired = {'version': 1, 'position': args.position}
    seed = previous is None or args.reset
    if previous == desired and not args.reset:
        return False  # User changes are deliberately not drift.
    if previous and previous.get('version') != 1:
        raise RuntimeError('Unknown layout version; inspect before migration')
    # A quiescent desktop is an explicit maintenance gate, not permission to
    # stop one. Never race xfconfd/dconf or guess a display/private bus.
    if active_session(home):
        raise RuntimeError('Desktop configuration is active. Close it and wait for stock idle teardown, or arrange an approved desktop-only shutdown; retry. No files changed.')
    config = home / '.config'
    session = config / 'xfce4/xfconf/xfce-perchannel-xml/xfce4-session.xml'
    if seed and not args.reset:
        existing = [session, config / 'xfce4/helpers.rc', config / 'plank/claw', config / 'dconf/user']
        if any(p.exists() for p in existing):
            raise RuntimeError('Existing desktop layout: preserve it or explicitly authorize --reset after reviewing backups and overrides')
    # Unknown autostart owners cannot safely be silently removed, even on reset.
    for directory in (Path('/etc/xdg/autostart'), config / 'autostart'):
        for entry in directory.glob('*.desktop'):
            cfg = configparser.ConfigParser(interpolation=None, strict=False)
            cfg.read(entry)
            if not cfg.has_section('Desktop Entry'):
                continue
            item = cfg['Desktop Entry']
            if item.get('Hidden', 'false').lower() != 'true' and any(name in item.get('Exec', '') for name in ('plank', 'xfce4-panel')):
                raise RuntimeError('Conflicting desktop startup owner: ' + str(entry))
    if seed and any((home / '.cache/sessions').glob('xfce4-session-*')):
        raise RuntimeError('Saved XFCE sessions can override failsafe startup; review and archive them before adopting this layout')
    if args.check:
        return True
    backup = home / '.local/state/openclaw-desktop/backups' / datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup.mkdir(parents=True, mode=0o700)

    def save(path, content):
        if path.exists() and path.read_text() == content:
            return
        if path.exists():
            target = backup / path.relative_to(home)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(config),
               XDG_DATA_HOME=str(home / '.local/share'), XDG_CACHE_HOME=str(home / '.cache'))
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'DISPLAY', 'SESSION_MANAGER', 'DCONF_PROFILE', 'GSETTINGS_BACKEND', 'DBUS_STARTER_ADDRESS', 'DBUS_STARTER_BUS_TYPE', 'XDG_RUNTIME_DIR'):
        env.pop(key, None)
    schema = 'net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/claw/'
    settings = {'position': repr(args.position)}
    if seed:
        apps = home / '.local/share/applications'
        profile = home / '.local/share/openclaw-desktop-chrome'
        profile.mkdir(parents=True, exist_ok=True, mode=0o700)
        profile.chmod(0o700)
        # Desktop Exec strings use double quotes, not shell quoting. Restrict
        # unusual home paths instead of producing a misleading broken launcher.
        if any(c in str(home) for c in ('"', '%', chr(92), '\n', '$', '`')):
            raise RuntimeError('Unsupported service home characters')
        flags = '--user-data-dir="%s" --no-first-run --no-default-browser-check --disable-dev-shm-usage' % profile
        entries = {
            'arcforge-browser.desktop': ('Browser', '/usr/bin/google-chrome-stable ' + flags + ' %U', '/opt/google/chrome/product_logo_48.png'),
            'thunar.desktop': ('Files', '/usr/bin/thunar %U', '/usr/share/icons/Adwaita/scalable/places/folder.svg'),
            'xfce4-terminal.desktop': ('Terminal', '/usr/bin/xfce4-terminal', '/usr/share/icons/hicolor/48x48/apps/org.xfce.terminal.png'),
        }
        for filename, (name, command, icon) in entries.items():
            values = {'Type': 'Application', 'Name': name, 'Exec': command, 'Icon': icon, 'Terminal': 'false'}
            if name == 'Files':
                values['StartupWMClass'] = 'Thunar'
            if name == 'Terminal':
                values['StartupWMClass'] = 'Xfce4-terminal'
            if name == 'Browser':
                values.update({'MimeType': 'x-scheme-handler/http;x-scheme-handler/https;text/html;', 'StartupWMClass': 'Google-chrome'})
            path = apps / filename
            save(path, ini_text(path, {'Desktop Entry': values}))
            subprocess.run(['desktop-file-validate', str(path)], check=True, env=env)
        subprocess.run(['update-desktop-database', str(apps)], check=True, env=env)
        helper = home / '.local/share/xfce4/helpers/arcforge-browser.desktop'
        save(helper, ini_text(helper, {'Desktop Entry': {
            'Version': '1.0', 'Type': 'X-XFCE-Helper', 'Name': 'Browser', 'Icon': '/opt/google/chrome/product_logo_48.png',
            'X-XFCE-Category': 'WebBrowser', 'X-XFCE-Binaries': '/usr/bin/google-chrome-stable;',
            'X-XFCE-Commands': '%B ' + flags + ';', 'X-XFCE-CommandsWithParameter': '%B ' + flags + ' "%s";',
        }}))
        path = config / 'xfce4/helpers.rc'
        # helpers.rc is a sectionless XFCE rc file, not a Desktop Entry.
        lines = path.read_text().splitlines() if path.exists() else []
        lines = [line for line in lines if not line.startswith('WebBrowser=')]
        save(path, '\n'.join(lines + ['WebBrowser=arcforge-browser']) + '\n')
        path = config / 'mimeapps.list'
        save(path, ini_text(path, {'Default Applications': {key: 'arcforge-browser.desktop;' for key in ('x-scheme-handler/http', 'x-scheme-handler/https', 'text/html')}}))
        launchers = []
        for index, filename in enumerate(entries, 1):
            name = '%02d-%s.dockitem' % (index, filename.removeprefix('arcforge-').removesuffix('.desktop'))
            launchers.append(name)
            save(config / 'plank/claw/launchers' / name, '[PlankDockItemPreferences]\nLauncher=' + (apps / filename).as_uri() + '\n')
        settings.update({'alignment': "'center'", 'icon-size': '48', 'hide-mode': "'none'", 'theme': "'Matte'",
                         'zoom-enabled': 'false', 'lock-items': 'true', 'auto-pinning': 'false', 'pinned-only': 'true',
                         'show-dock-item': 'false', 'tooltips-enabled': 'true', 'dock-items': repr(launchers)})
        props = [('general/FailsafeSessionName', 'string', 'Failsafe'), ('general/SaveOnExit', 'bool', 'false'),
                 ('sessions/Failsafe/IsFailsafe', 'bool', 'true'), ('sessions/Failsafe/Count', 'int', 5)]
        # Own this failsafe layout explicitly, not assumed distro slot meanings.
        for slot, command, priority in ((0, ['xfwm4'], 15), (1, ['xfsettingsd'], 20),
                                         (2, ['plank', '--name=claw'], 25), (3, ['Thunar', '--daemon'], 30), (4, ['xfdesktop'], 25)):
            base = 'sessions/Failsafe/Client%d_' % slot
            props.extend([(base + 'Command', 'array', command), (base + 'Priority', 'int', priority), (base + 'PerScreen', 'bool', 'false')])
        save(session, xml_text(session, 'xfce4-session', props))
        wallpaper = []
        # VNC-0 is TigerVNC's output name, not a display number. screen is the
        # Xvfb acceptance output. No session hook rewrites a user's wallpaper.
        for monitor in ('VNC-0', 'screen'):
            for workspace in range(4):
                base = 'backdrop/screen0/monitor%s/workspace%d/' % (monitor, workspace)
                wallpaper.extend([(base + 'last-image', 'string', args.wallpaper), (base + 'image-style', 'int', 5)])
        wallpaper.append(('desktop-icons/style', 'int', 0))
        path = config / 'xfce4/xfconf/xfce-perchannel-xml/xfce4-desktop.xml'
        save(path, xml_text(path, 'xfce4-desktop', wallpaper))
    path = config / 'dconf/user'
    if path.exists():
        target = backup / path.relative_to(home)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    commands = ['gsettings set %s %s %s' % (shlex.quote(schema), shlex.quote(key), shlex.quote(value)) for key, value in settings.items()]
    subprocess.run(['dbus-run-session', '--', 'sh', '-ec', '\n'.join(commands)], env=env, check=True)
    save(state, json.dumps(desired, sort_keys=True) + '\n')
    print('Backup: ' + str(backup), file=sys.stderr)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    parser.add_argument('--reset', action='store_true')
    parser.add_argument('--position', choices=('bottom', 'top', 'left', 'right'), default='bottom')
    parser.add_argument('--wallpaper', default='/usr/local/share/backgrounds/arcforge-mountains.jpg')
    args = parser.parse_args()
    try:
        print(json.dumps({'changed': apply(args)}))
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
