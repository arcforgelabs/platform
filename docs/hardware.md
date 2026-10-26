# Hardware

Physical business hardware that is not a cloud box. Operator workstations and
their tailnet tags are in `tofu/tailscale/devices.yaml` (platform#173). This
list holds the rest, including spares.

| Device | Kind | State | On the tailnet | Notes |
|---|---|---|---|---|
| raspberrypi | Raspberry Pi | Spare. To be wiped from scratch. | No (removed by Samuel, 26 Oct 2026, platform#194) | Possible test box. Small memory, so maybe too small for an agent. It ran the first monitoring stack. A newer Pi makes it more useful. |

## Use a spare again

Give it one job. Build it from code like any box: a fresh operating system,
one role tag and a single-use join key from its own OpenTofu stack. Then
update this list.
