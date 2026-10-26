# Remote desktop (RustDesk)

Decided by Samuel, 26 Oct 2026 (platform#155): RustDesk runs only over the tailnet, by direct IP access. There is no relay or ID server box and no public port. Each session needs a YubiKey touch and closes when idle.

What it costs: when Tailscale is down, RustDesk is down too. For servers the break-glass path is the Linode console (Lish).

## Layers

| Layer | Control | Owner |
|---|---|---|
| Network | Tailnet grant: only `group:operators` and `tag:operator-workstation` reach `tag:remote-desktop` on `tcp:21118`. Nothing else, no public port | `tofu/tailscale/policy.hujson`, applied on merge |
| Device | A device accepts sessions only when it has the second tag `tag:remote-desktop` | Tailscale device tags |
| Sign-in | A long permanent password (Bitwarden) plus RustDesk two-factor. The two-factor secret is in Yubico Authenticator with "Require touch", so each session needs a YubiKey touch. Trusted devices are off | Each controlled device |
| Session | Closed after 10 idle minutes; the device locks when the session ends; the session is recorded on the controlled device | Each controlled device |
| Account | Samuel's Tailscale sign-in uses his YubiKey; Tailscale key expiry stays on for these devices | Tailscale |

## Settings baseline

Set on each controlled device (the device you connect into), in Settings, or in the `[options]` section of the client's `RustDesk2.toml`. Keys from RustDesk's advanced settings reference (rustdesk.com/docs, client configuration). Check them again after each RustDesk upgrade.

| Key | Value | Why |
|---|---|---|
| `direct-server` | `Y` | Direct IP access, the only way in |
| `direct-access-port` | `21118` | Matches the tailnet grant |
| `whitelist` | `100.64.0.0/10,fd7a:115c:a1e0::/48` | Tailnet addresses only, a second wall behind the grant |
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

## Not tested yet

- Whether the client still contacts RustDesk's public ID servers when direct IP access is the only use. If it does, set the ID server to a local address so the device does not register outside.
- The exact settings file path on each device's install (user or service).
- The YubiKey touch flow on Samuel's devices.

## Steps to set up a device

1. Add `tag:remote-desktop` to the device in Tailscale.
2. Apply the baseline and turn on two-factor, with the secret in Yubico Authenticator ("Require touch").
3. From an operator device, connect to the device's tailnet address. Check: a YubiKey touch is needed, a non-tailnet address is refused, the session closes after 10 idle minutes.
