# Managed desktop baseline — platform#496

Source implementation, **not production activation or closure of #496**.
Ubuntu resolute AMD64, stock OpenClaw **2026.10.9 or newer**. This conservative
minimum matches the stock desktop/audio documentation inspected for this work;
older versions are not asserted to support the complete contract. Initial
installation uses the role's version; existing installations still use the
separately approved stock OpenClaw update lane. ARM64 fails before any desktop
package/configuration change because official Google Chrome Linux Stable is AMD64.

## Owners and triggers

1. An operator applies a reviewed, merged platform revision from
   prod-forge-gateway to the selected customer, with Samuel's go and a Deploy
   record. Ansible installs OS packages, artwork and per-service-user defaults.
2. The existing golden configuration owner adds only
   `desktop.host.enabled=true` and `desktop.host.managed=true`, with no port or
   password file. Other config is recursively preserved. Explicit attach
   settings (port/passwordFile, or an enabled non-managed source) refuse
   implicit migration. A read-only guard also refuses any existing loopback
   listener on port 5900, which stock OpenClaw otherwise prefers over managed
   mode. The guard runs in check mode too. It never stops the existing owner.
   The full initial role retains its existing stopped
   Gateway config merge; it is **not** the desktop-only update entry point.
3. Stock OpenClaw starts the desktop lazily on first viewer observation or
   computer discovery. It owns the display number, authenticated loopback
   TigerVNC, ephemeral password, private D-Bus, private PulseAudio, relay and
   idle teardown. XFCE reads persistent configuration at session startup.
   There is no install-on-viewer hook, custom VNC/audio service, login watcher,
   timer, or OpenClaw patch. Desktop access does not enable agent computer use.
4. XFCE's owned failsafe layout starts one Plank named claw and xfdesktop in
   priority group 25. Other clients are xfwm4 (15), xfsettingsd (20) and
   Thunar daemon (30). No panel or second Plank autostart is installed. Session
   saving is off. An existing saved session or competing autostart requires
   explicit operator review, not silent deletion.

**No automatic Ansible dispatcher exists yet.** Current APPLY_STACKS covers
OpenTofu/docs-site, tailscale and xforge-b2, not this role. Customer host-secret
handoff, approved customer OS patch dispatch and scheduled drift application
remain #117 rollout gates. Merging these files does not install a desktop on an
existing host. Connection-time desktop startup is automatic; provisioning is not.

## Apply and defaults versus overrides

For a newly onboarded customer, use the existing full playbook (README). For an
already onboarded, compatible managed desktop, the safe package/layout path is:

~~~sh
cd ansible
ansible-playbook playbooks/openclaw-gateway.yml -e customer=acme --tags desktop --check --diff
ansible-playbook playbooks/openclaw-gateway.yml -e customer=acme --tags desktop --diff
~~~

The desktop tag runs customer discovery, read-only guards and desktop tasks,
**not** base setup, golden config, Gateway stop/start, backups or tunnel changes.
It neither enables a previously disabled desktop nor migrates attach mode.
Those deliberate config changes need their own reviewed supported configuration
operation. Do not run the entire initial-install role as a desktop update.

Variables (inventory/extra-vars; the customer YAML schema is unchanged):

- `openclaw_gateway_desktop_enabled: false` opts out of management, including
  initial golden desktop enablement. It does not remove packages, disable an
  existing desktop, or delete data.
- `openclaw_gateway_desktop_position: bottom`; top/left/right are explicit
  alternatives. Changing this variable changes only position, preserving the
  user's other settings.
- `openclaw_gateway_desktop_reset_layout: false` is the default. Layout,
  wallpaper, launchers and defaults seed **once**, never at login; subsequent
  user edits are not drift. A deliberate true reset reapplies owned defaults
  and backs up affected files. Remove that override after the maintenance run.
- Existing unadopted layouts refuse replacement unless reset is explicitly
  authorized. Unrelated XFCE/MIME/helper keys are retained; browser state is
  never copied or deleted.

Configuration maintenance requires a quiescent desktop. The script detects the
service user's active XFCE/xfconf/dconf processes and refuses a seed/reset or
position change before touching its configuration. Close the viewer and wait for
stock idle teardown, or arrange a separately approved desktop-only shutdown
through supported OpenClaw controls. **The role never restarts it or the Gateway.**
Do not write live XFCE XML; any separately approved live adjustment must use
xfconf-query in the actual session's dynamically discovered DISPLAY/private
D-Bus environment. This initial implementation intentionally does not implement
a second session-discovery/live-update mechanism.

The browser uses /usr/bin/google-chrome-stable and a private persistent
~/.local/share/openclaw-desktop-chrome (0700). Desktop entry, XFCE helper,
HTTP/HTTPS/HTML defaults and the dock select that same binary/profile.
Only no-first-run, no-default-browser-check and disable-dev-shm-usage are added;
sandbox disabling is never used. Chrome's packaged sandbox/AppArmor support is
used, not a custom broad exception. Renderer sandbox status still needs real
launch acceptance on the supported VM. Browser, Files and Terminal use packaged
Chrome/Adwaita/XFCE icons and hover names; dock is 48px, centred, pinned-only,
non-hiding and non-zooming, with auto-pinning off.

PulseAudio and its utilities are prerequisites only. No extra daemon or host
microphone capture is configured. Stock OpenClaw owns a private output route;
audio starts muted and the authenticated viewer must click Unmute. Actual
playback is not proven by package presence.

## Package and security update policy

APT uses the official signed Google Stable source with an architecture-specific
source and a reviewed, scoped public key (files/desktop/README.md). No PPA,
source build, test-browser cache or globally trusted Google key is introduced.
Legacy google-chrome.list refuses implicit migration. The package's documented
repo_add_once/repo_reenable_on_distupgrade switches are false so this role is the
single source-file owner; the package may update its own unused keyring.

Provisioning refreshes signed metadata and simulates a no-recommends,
no-upgrade install, rejecting upgrades or removals before the real present-only
install. NEEDRESTART_MODE=l prevents needrestart from restarting other services;
it is not a guarantee that arbitrary package maintainer scripts never act.
Review the actual package transaction in a clean VM before rollout.

Chrome security updates must join the approved OS maintenance transaction:
refresh signed metadata, record installed/candidate versions and apt policy,
simulate the specific upgrade, review all upgrades/removals, then apply with
NEEDRESTART_MODE=l in the approved window. Restart the desktop/browser only
with approval and verify profiles/access afterwards. **The existing Ubuntu
unattended-upgrades switch does not imply Google updates are allowed.** No
Google unattended origin rule or automatic customer update dispatcher is added
here; that missing patch gate must be closed before production acceptance.
Signing-key/subkey renewal is a reviewed source change, not an expired-key bypass.

## Recovery and image hygiene

Changed user files and the dconf database are backed up under
~/.local/state/openclaw-desktop/backups/<UTC timestamp> before replacement.
Keep a pre-apply host snapshot and record package versions plus the platform
revision in the Deploy record. For rollback, keep the desktop quiescent, restore
only the files listed in that maintenance backup (including layout.json and
.config/dconf/user when present), and reapply the previous reviewed platform
revision through the same desktop-only path. A prior missing file needs an
explicit reviewed removal/archival decision; do not bulk-delete a home folder.
Restore/review package state in the approved OS lane; routine Chrome downgrades
are not assumed safe or available. No automatic data/database/config rewind.
Clean-VM upgrade/rollback with preserved profiles and access remains unproven.

Build images from system packages and reviewed assets only. Exclude all service
user .openclaw state/secrets, browser profiles/cookies, VNC credentials, runtime
D-Bus/PulseAudio state and machine identity. Seed per-user defaults when applying
to the new host; do not clone a reference user's home or runtime.

## Focused proof and remaining acceptance

Run without applying Ansible/apt to the development host:

~~~sh
python3 -I ansible/roles/openclaw-gateway/tests/test-desktop-layout.py
python3 -I ansible/roles/openclaw-gateway/tests/prove-desktop-startup.py
python3 -I ansible/roles/openclaw-gateway/tests/prove-desktop-startup.py --stock-priority
~~~

The last command is an intentional negative control and must exit nonzero.
Temporary HOME, private D-Bus and Xvfb-selected display isolate the proof; no
production HOME or live display is touched. The boundary test invokes the real
configurator and real GSettings/XDG tools: check is read-only, a second apply is
unchanged, position override preserves user defaults/profile data, adoption
backs up/retains unrelated keys, and a real xfconfd prevents XML replacement.
The startup proof uses a fresh XFCE session and measures /proc process starts,
not viewer first paint or the complete stock managed-VNC lifecycle.

Observed 2 November 2026: two boundary tests passed in 1.588s; final new layout
process-start gap 0.01s with exactly one Plank and no panel. Negative control at
wallpaper priority 35 failed at 16.02s. Re-run after final edits; exact final
commands and limitations are in the parent handoff. Base commit has no desktop
implementation, so this is an explicit stock-priority regression control, not
a claim that a pre-existing role test ran red on the base revision.

**Still required before #496 closes:** clean resolute AMD64 VM Ansible apply,
second apply/check, signed metadata/transaction inspection, real managed cold
start/reboot/idle teardown/reconnect, actual dock clicks and hover/running
indicators, exo-open HTTPS launch with renderer Seccomp=2/NoNewPrivs=1, a real
1920x1080 screenshot and separate viewer paint timing, authenticated access and
revocation/Gateway health, private audio playback/unmute, supported sizing,
security-update dispatch, and profile/access-preserving upgrade/rollback.
The Xvfb proof does not substitute for these gates. No live deployment occurred.

## Parent verification — 2 November 2026

At source revision bd916d6, the parent reran the two layout tests: both passed
in 1.277 seconds. The isolated fresh-session proof reported a 0.01-second gap,
one Plank and no panel. The diff check passed.

An isolated validation environment with ansible-core 2.17.7 ran the actual
playbook syntax check successfully. The desktop-tag task list contained only
customer discovery, read-only role guards and desktop tasks. It contained no
Gateway stop/start, base, golden, backup or tunnel task. Dynamic customer hosts
were absent during these read-only checks, as expected. No host apply ran.

This extends source proof only. All clean-VM, distribution, update and runtime
acceptance gates above remain open. No source was pushed or deployed.
