# R1 Tailscale audit detection (offline)

Design docs: [`docs/tailscale-r1-detection-relay.md`](../../docs/tailscale-r1-detection-relay.md).

| Script | Role |
|---|---|
| `match-receipt-to-audit.py` | One receipt ↔ one in-window policy update; ≤1h window; mandatory SSH sig |
| `scan-unmatched-audit.py` | Default-deny; verified receipts; per-receipt skip+alert; traceback→exit 2; drill-only uid relax |
| `test-relay-policy.py` | Deny every gateway→relay port; ACL hostpart context-aware vs grant (no strip) |
| `push-receipt-grafana` / `*-heartbeat` | Committed Loki host:port + exact `/loki/api/v1/push` |
| `poll-config-audit.py` | Ark pull: `logs:configuration:read`; missing/non-list `logs` → non-zero |
| `collect-stream-dump` | **Drill-only** helper — not the production dump producer |
| `vector/r1-stream-dump.yaml` | Vector `splunk_hec` (tailnet bind) → dated NDJSON under `stream-events/` |
| `reconcile-stream-vs-pull.py` | Gap alert; multi-file NDJSON; crash→exit 2; ignore mid-write last line |
| `run-audit-poll` | Fail-closed without `HEARTBEAT_PUSH_OK`; heartbeat **after** advance; daily retention rescan; receipt prune ≥48h |
| `stream-liveness-heartbeat` | Real liveness: `systemctl` + dump mtime (+ optional Vector metrics) |
| `relay_identity.py` | Shared relay identity (membership **and** reach-set fingerprint; Ark (a)) |
| `alerts/*.yaml` | Absence / gap / scan / dump-missing / corrupt / missing / position-stale / reconcile_failed / scan_failed |
| `systemd/vector-r1.service` | After=`tailscaled` so HEC binds a real tailnet address |
| `systemd/r1-relay-heartbeat.{service,timer}` | Relay heartbeat timer (unprovisioned) |
| `systemd/r1-stream-liveness.{service,timer}` | Stream liveness timer (unprovisioned) |
| `test-r1-offline.sh` | Offline suite (also `.github/workflows/r1-offline.yml` + shellcheck) |

**Loki pin:** committed `loki_config` host + port `443` + path `/loki/api/v1/push`
(`logs-prod-us-central1.grafana.net`). Value is **unverified until checked live**.

**Stream dump:** Vector sole writer — date-templated UTC
`/var/lib/arcforge/r1/stream-events/%Y-%m-%d.json` (`timezone: UTC`). Poll
`--stream-dump` is that directory; reads day-before(window start)→today UTC so
late midnight delivery cannot false-gap. Quiet days (dir exists, no dated file)
are an empty stream — not `dump_missing`. Retention
(`ARCFORGE_R1_STREAM_RETENTION_DAYS`, default 7) must be an integer ≥ 2,
validated before any state change; prune by UTC date. Incomplete final NDJSON
lines ignored. Reconcile/scanner crashes exit 2; exit 1 with no/whitespace/
non-JSON gap lines is fail-closed.

**Dump dir group + setgid (Ark 10 / Rig r17 #5 / r18):** provision
`/var/lib/arcforge/r1/stream-events` as `vector:r1-dump-read` mode **2750**
(setgid, group-read/execute, **not** group-write) so Vector (owner) can
append dated NDJSON while new files inherit group `r1-dump-read` and readers
cannot create/rename/delete entries. `vector-r1.service` uses **UMask=0027**
(not 0077) so dumps are group-readable by `r1-dump-read`.
`r1-audit-poll.service` and `r1-stream-liveness.service` set
`SupplementaryGroups=r1-dump-read` — **not** `SupplementaryGroups=vector` —
so readers can read the dump but **cannot** read `/etc/arcforge/r1/vector.env`
(HEC token) and cannot write the dump. Receipts stay outside that tree.

**Admin pin (Rig r17 #1 / r18):** `test-relay-policy.py --admin-src` must be a
literal `/32` or `/128`, or a hosts alias with `--admin-src-pin` (the pin is
outside the policy under test). Rejects `/10`, `*`, `allnodes`, and
autogroups. Alias→`/10` or alias→another host is denied even when the grant
src string matches the alias.

**HEC token (Ark 10):** `vector/r1-stream-dump.yaml` reads
`${ARCFORGE_R1_HEC_TOKEN}` from EnvironmentFile
`/etc/arcforge/r1/vector.env` (**0640 root:vector**) — never an inline
`REPLACE_HEC_TOKEN`. Same file sets `ARCFORGE_R1_RELAY_TAILNET_ADDR`. Token
readable by group `vector` only.

**Unit hardening (Ark 10):** `systemd/*.service` use `NoNewPrivileges`,
`ProtectSystem=strict` + `ReadWritePaths`, `PrivateTmp`, `ProtectHome`,
`UMask=0077`, empty `CapabilityBoundingSet`, `RestrictAddressFamilies`.
`run-audit-poll` refuses `--creds` / `--token-file` unless mode **0600** and
owned by the service user.

**Fail closed (Ark 2/4):** refuse runs without `ARCFORGE_R1_HEARTBEAT_PUSH_OK=1`
(would advance blind). Corrupt/missing-state alert pushes block advance.
Missing/corrupt state → **retention-window** rescan with dedupe (not last
15m). Daily full rescan (`ARCFORGE_R1_FULL_RESCAN_SECS`, default 86400).
Poll heartbeat is pushed **after** state advance and carries `last_advanced`;
`poll_position_stale` when the saved position is too old. Receipts kept ≥
`ARCFORGE_R1_RECEIPT_RETENTION_DAYS` (default 2 / 48h).

**Token mints (Ark 6 / Rig r17 #4):** allow-list OAuth mint only with exact
`actor` for named read-only clients (relay audit, #137 read). Write-client
mint matches signed receipt `mint_actor` + `token_minted_at` (never unsigned
`operator`, never `displayName`). Never allow-listable: logstream endpoints,
OAuth clients, auth/API keys, tailnet lock, webhooks, relay tag changes.
Per-poll mint stays a deliberate canary.

**Known issue:** hard-coded `DEFAULT_READONLY_MINT_ACTORS` names
(`relay-audit-read`, `arcforge-r1-audit`, `tailscale-export-read`,
`arcforge-tailscale-read`) need confirmation against real Tailscale actor
IDs before live enable.

**Pull path receipts:** `run-audit-poll --receipts-dir` plus a separate
root-owned `--allowed-signers` (uid 0, no group/other write on the **whole
path chain**; refuse symlinks — resolved path to `ssh-keygen -f`; never under
the receipts tree). `ARCFORGE_R1_DRILL` / `ARCFORGE_R1_TRUST_ANCHOR_RELAX_UID`
only with `run-audit-poll --drill`. Each receipt must match **exactly one**
in-window policy update; `plan_sha256`→`policy_sha256` binding is a **#135**
write-path requirement (see `receipt-schema.md`). **Without receipts on the
relay, every legitimate ACL apply alerts on the pull path** (by design).

**Receipt delivery (Ark 12):** workstation → relay over the **OpenSSH admin
path** only (named admin → `tcp:22`). Never via the gateway. Land files in
`--receipts-dir` which **vector cannot write** (not the setgid dump dir).

**Relay identity / reach (Ark (a)):** a verified receipt may silence a
broad-alias change only when **membership and computed reach set** (srcs×ports
+ ssh + nodeAttrs) are both unchanged. Membership-unchanged alone never
silences.

**Tailworm (Ark 11):** `tailscale up` without `--ssh`, then
`tailscale set --ssh=false`; `apt-mark hold` the version pin;
`relay-heartbeat` reports `RunSSH` + version and alerts on mismatch.

**`receipt_absent` cadence:** 24h lookback + `for: 24h` ≈ ~48h quiet (intentional).

**Premium fact (receipt 8 Oct 2026):** Samuel's tailnet plan is Premium - Self Serve.

Live enable / provision: **NOT DONE**.
