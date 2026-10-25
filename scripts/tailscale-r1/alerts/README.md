# R1 Grafana absence / gap alerts (unprovisioned)

**Do not provision from this PR.** These LogQL / alert-rule sketches are the
repo definition of what Samuel wires in Grafana Cloud. Alerts fire from
Grafana Cloud → Samuel — never via the gateway.

| File | Series / check | Intent |
|---|---|---|
| `drift-heartbeat-absence.yaml` | `job=arcforge_tailscale_drift_heartbeat` | Gateway drift job silence |
| `relay-heartbeat-absence.yaml` | `job=arcforge_tailscale_relay_heartbeat` | Independent relay liveness |
| `receipt-stream-absence.yaml` | `job=arcforge_tailscale_apply_receipt` | Apply receipt stream silence |
| `audit-poll-absence.yaml` | `job=arcforge_tailscale_audit_poll_heartbeat` | Ark pull path didn't run |
| `stream-liveness-absence.yaml` | `job=arcforge_tailscale_stream_liveness` | Accident-guard: stream quiet too long |
| `stream-vs-pull-gap.yaml` | alert from reconcile-stream-vs-pull | API had events stream missed |
