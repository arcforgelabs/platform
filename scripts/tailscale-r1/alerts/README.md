# R1 Grafana alert rules (unprovisioned)

Grafana **file provisioning** format (`apiVersion: 1` / `groups` / `rules`) per
[Grafana docs](https://grafana.com/docs/grafana/latest/alerting/set-up/provision-alerting-resources/file-provisioning/).
**Do not provision from this PR.** Replace `REPLACE_LOKI_UID` with the Cloud
Loki datasource UID before import. Route: Grafana Cloud → Samuel (never via gateway).

| File | Intent |
|---|---|
| `r1-absence-alerts.yaml` | Drift / relay / receipt / audit-poll / stream-liveness absence |
| `r1-stream-vs-pull-alerts.yaml` | Gap / scan unmatched / dump-missing / poll_state_corrupt / poll_state_missing / poll_position_stale / reconcile_failed / scan_failed |
