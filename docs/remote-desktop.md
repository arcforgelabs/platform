# Remote desktop (RustDesk)

Decided by Samuel, 26 Oct 2026 (platform#155): RustDesk runs only over the tailnet, by direct IP access. There is no relay or ID server box and no public port. Each session needs a YubiKey touch and closes when idle.

What it costs: when Tailscale is down, RustDesk is down too. For servers the break-glass path is the Linode console (Lish).

## Layers

| Layer | Control | Owner |
|---|---|---|
| Network | Tailnet grant: only `group:operators` (Samuel's own devices, which carry no tag) reaches `tag:remote-desktop` on `tcp:21118`. Nothing else, no public port | `tofu/tailscale/policy.hujson`, explicitly applied through the gateway with a Deploy record |
| Device | A device accepts sessions only when it has the second tag `tag:remote-desktop` | [`tofu/tailscale/devices.yaml`](../tofu/tailscale/devices.yaml) ([workstations.md](workstations.md)) |
| Sign-in | A long permanent password (Bitwarden) plus RustDesk two-factor. The two-factor secret is in Yubico Authenticator with "Require touch", so each session needs a YubiKey touch. Trusted devices are off | Each controlled device |
| Session | Closed after 10 idle minutes; the device locks when the session ends; the session is recorded on the controlled device | Each controlled device |
| Account | Samuel's Tailscale sign-in uses his YubiKey; Tailscale key expiry stays on for these devices | Tailscale |

## Settings baseline

Set on each controlled device (the device you connect into) by the `workstation` Ansible role, from the forge server ([workstations.md](workstations.md)). The list it applies is `workstation_rustdesk_options` in [`ansible/roles/workstation/defaults/main.yml`](../ansible/roles/workstation/defaults/main.yml); this table explains it. Two-factor is set by hand. Keys from RustDesk's advanced settings reference (rustdesk.com/docs, client configuration). Check them again after each RustDesk upgrade. The RustDesk release is pinned there too (`workstation_rustdesk_version`, the `.deb` URL and its sha256); the role installs it on a Linux device that runs another version, so nobody presses the app's Download button.

| Key | Value | Why |
|---|---|---|
| `direct-server` | `Y` | Direct IP access, the only way in |
| `direct-access-port` | `21118` | Matches the tailnet grant |
| `whitelist` | `100.64.0.0/10,fd7a:115c:a1e0::/48` | Tailnet addresses only, a second wall behind the grant |
| `custom-rendezvous-server`, `relay-server` | `127.0.0.1` | No outside ID or relay server. An empty value means RustDesk's public servers; the old `rustdesk.rodda.xyz` goes with `prod-monitoring` |
| `enable-lan-discovery` | `N` | Not visible on the local network |
| `enable-udp-punch`, `enable-ipv6-punch`, `enable-webrtc` | `N` | No NAT traversal paths; the tailnet is the only path |
| `approve-mode` | `password` | Works unattended |
| `verification-method` | `use-permanent-password` | No one-time passwords on screen |
| two-factor (Settings, Security) | on, secret in Yubico Authenticator with touch | One YubiKey touch for each session |
| `enable-trusted-devices` | `N` | A device never skips two-factor |
| `allow-auto-disconnect`, `auto-disconnect-timeout` | `Y`, `10` | Idle sessions close after 10 minutes |
| `lock-after-session-end` | `Y` (on the controlling device) | The remote screen locks when you leave |
| `allow-auto-record-incoming` | `Y` | A local recording of each session |
| `access-mode` | `custom` | Only the permissions below |
| `enable-keyboard`, `enable-clipboard` | `Y` | Needed to work |
| `enable-file-transfer` | `Y` | Needed to move files; turn off on a device that does not need it |
| `enable-terminal`, `enable-tunnel` | `N` | No shell or port tunnel through RustDesk; use SSH over the tailnet |
| `enable-camera`, `enable-audio`, `enable-remote-printer` | `N` | Not needed |
| `enable-remote-restart`, `enable-block-input`, `enable-privacy-mode` | `N` | A remote user cannot restart the device, block local input or hide the screen |
| `allow-remote-config-modification` | `N` | A session cannot change these settings |
| `allow-insecure-tls-fallback` | `N` | The default; never on |

## Red shield on the session tab

A session shows a red shield with an X. This is expected. RustDesk shows a green shield only when an ID server has signed the other device's key. We have no ID server, so RustDesk does not check the key or add its own encryption, and it marks the session as not secure. The tailnet protects the session instead: WireGuard encrypts all traffic, and only a device that has the tailnet grant reaches `tcp:21118`. A pinned key does not make the shield green without an ID server. To get a green shield we would need an ID server (`hbbs`) on the tailnet, which is a new box. Samuel saw the red shield on 27 Oct 2026 (platform#173).

## Not tested yet

- Whether `rustdesk --option <key>` prints the value on RustDesk 1.4 (the role's check depends on it).
- The exact settings file path on each device's install (user or service).
- The YubiKey touch flow on Samuel's devices.

## Devices

Samuel set the scope on 27 Oct 2026 (platform#173): RustDesk works only between devices on the tailnet. A device that is not on the tailnet is not supported. The first path is the laptop into workstation-01.

| Device | Role | On the tailnet | RustDesk |
|---|---|---|---|
| `samuel-laptop` (`workstation-02-framework`) | Controlling: you connect from it | yes, no tag (acts as Samuel) | Connect to `100.124.141.68:21118` (workstation-01's tailnet address). Nothing deploys to it |
| `workstation-01-x-forge` | Controlled: you connect into it | yes, `tag:workstation`, `tag:remote-desktop` | The baseline above, from `sudo platform-workstation apply workstation-01-x-forge <commit> remote-desktop` on the forge server |

Read 27 Oct 2026, before the cutover: workstation-01 ran RustDesk 1.4.4 on the old `rustdesk.rodda.xyz` relay (prod-monitoring), with no direct access and no TCP listener on 21118.

## Future work

Not supported now. Each needs the device on the tailnet first.

- `win11-gpu`, the Windows VM on X Forge. Not on the tailnet. Removed from both device lists.
- `xforge-windows`, X Forge booted into Windows. On the tailnet with its tags; the RustDesk job runs on it later.
- Kathryn's MacBook Air and the Pixel 6a. Not on the tailnet (the Pixel left it on 27 Oct 2026). They lose RustDesk when the relay on `prod-monitoring` goes.
- Sessions into the laptop. Samuel chose one direction on 27 Oct 2026: the laptop connects to workstation-01, never the reverse. workstation-01 runs agents and the laptop acts as Samuel, so no grant reaches the laptop on `tcp:21118`.

## Steps to set up a device

Follow [workstations.md](workstations.md), Add a device. Then, on an operator device, connect to the device's tailnet address and check three things: a YubiKey touch is needed, a non-tailnet address is refused, and the session closes after 10 idle minutes.
