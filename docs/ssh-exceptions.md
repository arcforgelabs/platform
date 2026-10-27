# SSH exceptions

Each box has one SSH door. The door is OpenSSH, on the tailnet only, with
OpenBao short SSH certificates. Tailscale SSH is off (Samuel, 26 October 2026,
platform#194; Tailworm, security#11).

The code can build either door. Only one is on for each box. A box that runs
both doors, or that runs Tailscale SSH, is an exception. Each exception needs a
specific reason and an end date, and it must be in the table below.
`tofu/tailscale/test-policy.py` fails a pull request when:

- a rule in the `ssh` section of `tofu/tailscale/policy.hujson` names a
  destination tag that is not in this table,
- a cloud-init template or Ansible file under `tofu/` or `ansible/` turns on
  Tailscale SSH (`--ssh`) in a stack or role that is not in this table, or
- the end date of an exception has passed.

The break-glass path is the provider's web console (Linode or Vultr). It is not
a second SSH door, so it needs no entry here.

## Switch a box to Tailscale SSH

Only after the gate in platform#194 passes and Samuel says yes. One pull
request per box. It turns Tailscale SSH on and turns OpenSSH off in the same
change, so the box never has two doors.

## Exceptions

| Where | Door | Reason | Ends | Record |
|---|---|---|---|---|
| `tofu/prod-forge-openbao` | Tailscale SSH (`--ssh` in cloud-init) | Old code, box not live. The fix is draft pull request #198. Do not build the box from this code. | 2026-11-09 | platform#194, #198 |

Remove a row in the pull request that ends its exception.
