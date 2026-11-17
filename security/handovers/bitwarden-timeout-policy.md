# Handover: Bitwarden timeout action

Status on 2026-10-29. Open work is tracked in [#22](https://github.com/arcforgelabs/security/issues/22).

## Goal

Every Bitwarden client of an Arc Forge member uses the timeout action "Log out", not "Lock".

## Done

- Cause found: the upstream bug [bitwarden/clients#21755](https://github.com/bitwarden/clients/issues/21755). The desktop app writes `null` for the action while only one action is available (for example, at logout). After the next login it turns `null` into `Lock`. No local script, cron job, systemd unit or policy changes the setting.
- **Arc Forge Labs** organization: the Session timeout policy is on (On system lock, action Log out). The Single organization policy is on too. The desktop app on workstation-01-x-forge received the policy.
- **Embark Earthworks** organization: Samuel turned on the Session timeout policy (action Log out) and the Single organization policy on 2026-10-29. At 02:15 UTC the desktop app had not synced it yet, so it is not checked locally.

## Open

1. **Owner gap**: the Session timeout policy does not apply to owners. Samuel is the owner of the organizations, so his own desktop app still has the bug.
   - Proposed fix: a read-only user service on the workstation. It watches `~/.config/Bitwarden/data.json` and shows a desktop notification when the action of the account is not `logOut`. It must not write to Bitwarden files, because the app keeps the state in memory and overwrites the file.
   - Not built. Get Samuel's yes first.

## Decisions

- Out of scope: **Horizon Pro Health Group**. Its owners manage their own Bitwarden policies; Arc Forge does not set them.
- Single organization stays on. A normal member belongs to one organization only, so secrets cannot be shared across organizations by accident. Owners and admins are exempt.

## How to check

On the workstation, read the action without printing other values:

```sh
python3 -c 'import json,os; d=json.load(open(os.path.expanduser("~/.config/Bitwarden/data.json"))); print({k:v for k,v in d.items() if k.endswith("vaultTimeoutSettings_vaultTimeoutAction")})'
```

`data.json` holds encrypted vault data. Never print the whole file.
