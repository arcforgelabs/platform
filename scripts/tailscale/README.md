# Tailscale policy tooling

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).
Operator steps: [`docs/tailscale-iac-runbook.md`](../../docs/tailscale-iac-runbook.md).

**Stack:** read-only export/diff from **#137** is on **`main`**; write path on
held **#135** (base **`main`**); runbook on held **#136** (stacked on #135).
Do not merge #135/#136 until R1 detection exists. Reviews are **Rig** reviews
unless Samuel writes them.

## Read-only (from #137)

| Script | Role |
|---|---|
| `export-live` | Gateway-only wrapper (hostname pin + creds mode checks) |
| `export_fetch.py` | Parse creds in Python; OAuth fetch (no shell `eval`) |
| `diff-policy` | Canonical compare + Haven drift (exit 0/1/2/3) |
| `hujson_util.py` | String-aware HuJSON parse + port/dst helpers |
| `test-export-diff.sh` | Offline + fake-API e2e tests (#137) |
| `test-mint-apply.sh` | Offline mint-apply-token scope/opener tests (#135) |

**Creds:** `/etc/arcforge/secrets/tailscale/policy-read.env` — owner = runner
(drift user), not root; mode 0400 or 0600; KEY=VALUE parsed in Python only
(never `source`, never `eval`).

**Auth (scope is the control):** OAuth client id+secret only outside drill.
Mint with explicit scopes:

`policy_file:read devices:core:read devices:posture_attributes:read`

`devices:posture_attributes:read` is required by Tailscale alongside
`policy_file:read` ([trust credentials](https://tailscale.com/docs/reference/trust-credentials)),
even though this tool only reads core device fields for the Haven TSV.

Missing, empty, or broader `scope` in the token response → refuse (fail
closed). Personal `TAILSCALE_API_KEY` is refused outside drill. `--read-ok`
was dropped; scopes replace it.

**Transport:** `urllib` uses `ProxyHandler({})` (no `HTTPS_PROXY`), an
explicit system CA bundle (refuse if none found — no `SSL_CERT_FILE`
fallback), and a no-redirect handler (any 30x is an error so the Bearer
never follows to another host).

**API:** normal mode pins `https://api.tailscale.com`. Drill = localhost only
plus `DRILL=1` marker in the creds file (refuses unmarked / production path
reuse without the marker).

**Hostname:** fixed `/etc/arcforge/tailscale/export-expected-hostname` (root-owned);
no path overrides. Open item: Samuel `hostname -f`.

**Export files:** one ACL fetch (`Accept: application/hujson`) → write
`policy.live.hujson` and **derive** `policy.live.json` from the same bytes
(same policy version). Diff stays on canonical JSON.

## Write path (#135 — hold until R1)

| Script | Runs where | Credential |
|---|---|---|
| `mint-apply-token` | Samuel's workstation | YubiKey decrypt of write secret |
| `apply-guarded` | prod-forge-gateway | One-hour token + optional plan signature |
| `sign-plan` | Samuel's workstation | FIDO2 ed25519-sk |
| `check-sops-yubikey-only` | CI (`static`) | None (public `.sops.yaml` + ciphertext headers) |
| `drift-check` | gateway timer | Read-only OAuth (wraps #137 export-live + diff-policy) |
| `test-policy-expectations.py` | CI / local | None (reads `policy.hujson` when landed) |

Rules: no live `tofu plan`/`apply` from a cloud agent; no secret values in
git/issues/PRs/logs; write OAuth **client secret** never on the gateway.

**Apply token vs log-streaming:** `mint-apply-token` requests explicit scopes
`policy_file devices:core:read devices:posture_attributes dns:read
feature_settings:read`, checks the returned scope against the scopes
**actually requested** (not merely the default list), and refuses
missing/empty/broader, `all`, and `log_streaming` / `log_streaming:read`.
The token response field `scope` is cited in
[OAuth clients](https://tailscale.com/docs/features/oauth-clients) but
**unverified** until observed live here — if it is absent or wrong, minting
fails closed (including broader-than-requested responses;
[tailscale/tailscale#15456](https://github.com/tailscale/tailscale/issues/15456)).
Per
[trust credentials](https://tailscale.com/docs/reference/trust-credentials),
**`log_streaming` is the scope that can modify log-streaming *config*** — so
this apply token **cannot** change Tailscale log-streaming config. It **can**
still edit the `logstream@tailscale` *grant* via `policy_file`; **R1** detects
that. (R2 state tokens are Workers R2 only and also cannot change
log-streaming config.) SOPS decrypt is piped into the mint (no plaintext temp
file). API base pinned; same no-proxy / system-CA / no-redirect opener as #137.

**Plan check:** stacked PRs that edit `plan.yml` get no gateway plan until
that change is on `main` (platform#56) — not a merge signal.
