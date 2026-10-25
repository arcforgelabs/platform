# R1 — Tailscale config-audit detection & relay

Docs + offline/code on this PR. **No live stream enablement, no provisioning.**
Must exist before write-path PRs (#135 / #136) leave hold.

Relay hostname (if chosen): **`prod-arc-ts-audit-relay`**  
Relay tag: **`tag:ts-audit-relay`**  
Gateway tag: **`tag:gateway`** — cited from infrastructure
`configs/tailscale/policy.hujson` (live mesh), not platform `tofu/tailscale`.

**Plan:** Premium (Samuel) covers log streaming ([Tailscale pricing / log
streaming](https://tailscale.com/docs/features/logging/log-streaming)). Private
endpoints need a `logstream@tailscale` → relay grant in repo policy **before**
enablement; `test-relay-policy.py --require-logstream` and reconcile/drift
expect it.

## Status (honest)

| Item | Status |
|---|---|
| Mandatory SSH signature; window-bound signed message; in-window match only | Offline code |
| Default-deny allow-list (validated rules; no eventGroupID-only exempt) | Offline code |
| Policy deny gateway/`autogroup:tagged`/IP/alias/monitoring→Vector | Offline code |
| push-receipt https + Grafana pin + logs:write proof + signature in payload | Offline/dry-run |
| Drift + relay heartbeats → Grafana Cloud; alerts never via gateway | Offline/dry-run |
| Live stream enable / provision relay | **NOT DONE** |

## 1–4. Match, scan, push, drift

See `scripts/tailscale-r1/README.md`. Signatures are mandatory. Signed message
includes `token_minted_at` / `token_expires_at`. Events outside that window
cannot match. `scan-unmatched-audit` never exempts by `eventGroupID` alone.

**Heartbeats:** gateway drift heartbeat and **relay** heartbeat both POST to
Grafana Cloud Loki (`logs:write` only). Grafana absence alerts → Samuel.
**Compromised gateway can keep its own stamp fresh** — relay heartbeat + audit
stream are the independent line. Alerts must not route through the gateway.

## 5. Relay placement — Ark + Rig (do not provision)

Detection must sit **outside the control of every credential the watched host
holds** (Linode token, SSH/tailnet access, Cloudflare tokens). **prod-monitoring fails
that test** (alerts already flow via the gateway path; the gateway’s Linode token
can reboot it and any Linode in the same account).

Tailscale has no native Grafana Cloud destination. Splunk HEC destination
accepts any **https** URL ending in `/services/collector/event`
([log streaming SIEM](https://tailscale.com/docs/features/logging/log-streaming)).
Grafana Loki still needs a translator (Worker/Vector).

### Cloudflare tokens the gateway can hold (from this repo)

| Token / env | Where documented | Scope summary |
|---|---|---|
| `CLOUDFLARE_API_TOKEN` in `plan/*.env` / `apply/*.env` | `ansible/roles/gateway-runner/README.md` (allowed env names) | Per-stack plan/apply tokens |
| `platform-bootstrap-plan` | `tofu/bootstrap/README.md` | Workers R2 Storage Bucket Item **Read**, bootstrap state bucket only |
| `platform-bootstrap-apply` | `tofu/bootstrap/README.md` | Workers R2 Storage **Write**, TTL 1d; revoke after apply |
| Customers apply token | `tofu/customers/README.md` | Access, Tunnel, DNS (arcforge.space), R2, … |

A Worker receiving HEC **only counts** if none of those gateway-held tokens can
edit that Worker (separate Cloudflare account / account token with no Workers
write on the relay account).

### Options

| Option | What | Cost | Outside gateway credentials? | Notes |
|---|---|---|---|---|
| **(i) Separate-account Nanode** = **`prod-arc-ts-audit-relay`** | Dedicated Vector/HEC box; YubiKey login on that Linode account | ~$5 USD/mo ([Linode shared CPU](https://www.linode.com/pricing/)) | **Yes** — gateway Linode token cannot reboot/delete it | **Rig + Ark pick.** Policy deny `tag:gateway`; own Grafana heartbeat; alerts from Grafana Cloud only |
| **(ii) Restricted Linode user / narrowed PAT** | Same account; gateway token cannot touch the relay Linode | $0 incremental + ops cost | **Only if** grants verified | Restricted user: `add_linodes=false`, entity grant only on gateway Linodes ([linode_user grants](https://registry.terraform.io/providers/linode/linode/latest/docs/resources/user); [PUT user grants](https://techdocs.akamai.com/linode-api/reference/put-user-grants)). PATs are **category** scopes (`linodes:read_write`), not per-Linode — a write-scoped PAT still hits every Linode the user can see. Prefer a restricted **user** whose grants omit the relay, then mint the gateway PAT as that user. Easy to get wrong; re-verify after every grant change |
| **(iii) Serverless HEC (e.g. Cloudflare Worker → Loki)** | Public https HEC URL for Tailscale Splunk destination | Worker cheap; egress | **Only if** gateway CF tokens cannot edit the Worker | Cite: Tailscale Splunk URL may be any https HEC path. workerd is open source ([github.com/cloudflare/workerd](https://github.com/cloudflare/workerd)) — exit path exists. Trade-off: you own the HEC↔Loki adapter; inventory gateway CF tokens above |
| **A (rejected as default)** | Vector on prod-monitoring | $0 | **No** — fails Ark’s “outside every watched-host credential” test | Keep as inferior alternative only |

**Recommendation (Rig + Ark):** **(i) separate-account Nanode**. Samuel decides;
**provision nothing** from this PR. Whichever lands needs: policy deny for
`tag:gateway` (+ tagged/IP/alias/monitoring Vector ports); relay heartbeat;
Grafana Cloud alerts never via gateway; `logstream@tailscale` grant before
private endpoint.

## 6. Hold gate

#135 / #136 stay **blocked** until R1 live enablement is agreed.
