# Octopool — public-only maintainer relay (#891)

Pinned unchanged openclaw/octopool at 447ca6e9cdb62b0db9b0687d14288c7ced7ebfbd; provenance is bundle/RELEASE.
The Worker build and all 26 upstream migrations are byte-for-byte upstream.
No upstream account, domain or OAuth client ID is deployed. The upstream UI's
branding/help links remain upstream, intentionally; this is not an application fork.

## Ownership and boundary

- Octopool is an org-gated **public repository read relay**. A scoped owner is not
  a private-repository grant. Upstream public-visibility enforcement remains intact.
- The server is GET-only for GitHub. Publications retain each writer's local GitHub
  identity through the qualified upstream CLI and its fresh string-protection policy.
  Private/native fallback is local, not a private relay. No writer key enters this stack.
- Samuel authorized the dedicated App, OAuth, verifier and admin roles.
  The read-only App selects the public organization OpenClaw fork.
  Do not transfer the existing Platform App or expand its installation.
  The separately approved verifier token is not a pooled identity or a writer key.
- Caller login is upstream `octopool login https://octopool.arcforge.au`. The upstream CLI exchanges the
  local user's GitHub token, issues one independently rotating per-machine token,
  and keeps its protected auth store. Verify actual binary/custody before login.
- D1 and all three SQLite DO classes retain upstream's fixed wnam placement hints.
  No second-host proxy or Access authentication protocol is introduced.
- State is encrypted in its own R2 bucket with its own SOPS passphrase and distinct
  plan/apply keys. This is a main-only stack: PR code never receives those secrets.
  Bootstrap alone owns R2 bucket administration, including the Actions-log bucket.

## Credential custody

Samuel authorized the dedicated credentials on 8 November 2026.
The [Arc Forge Octopool App](https://github.com/organizations/arcforgelabs/settings/apps/arc-forge-octopool)
selects only the public `arcforgelabs/openclaw` repository.
Actions, Checks, Contents, Issues, Metadata, Pull requests, Commit statuses and
organization Members permissions are read only. The Platform App is unchanged.
Webhooks and device flow are off. The OAuth callback is
`https://octopool.arcforge.au/login/github/callback`; wildcard matching is off.

`secrets/octopool/service.sops.json` holds the PKCS#8 App key, OAuth client secret
and independent admin token. It uses the existing platform recovery recipients.
No publication credential is included. The secret register records their dates.
The encrypted file excludes short-lived verifier tokens.

Live proof passed for two distinct one-hour installation tokens with only
Members and Metadata read. The exact upstream GraphQL query found the allowed
organization and numeric user ID. Public read passed; private read returned 404.
The journal
holds the App-token results. Those short-lived tokens are not the deployed verifier.

Samuel then selected a scoped 90-day fine-grained verifier token.
Its owner is `IAMSamuelRodda`; its resource owner is `arcforgelabs`.
Its only explicit permission is organization Members read.
Repository access is public only. No private repository or write permission is granted.
`secrets/octopool/verifier.sops.json` holds it with the same recovery recipients.
It expires on 6 February 2027. The secret register and its Grafana key alert own its dates (`docs/secrets/README.md`, Alerts).
Arc owns rotation work; Samuel supplies GitHub sign-in when needed.
No new timer or automatic token-renewal service is needed.

The fine-grained token passed the exact upstream GraphQL membership query and
numeric identity check. REST membership returned active 200.
Public visibility returned 200 with `private=false`; private access returned 404.
These are direct GitHub checks, not proof of a live relay.
Recovery decryption, provider activation and client acceptance remain pending.

## Source proof

On an uncredentialed build host with Node 24 and pnpm 11.28.2:

```sh
env -u CLOUDFLARE_API_TOKEN scripts/octopool/check-bundle.sh

tofu -chdir=tofu/octopool init -backend=false -lockfile=readonly

tofu -chdir=tofu/octopool validate

tofu -chdir=tofu/octopool test

python3 -I scripts/octopool/test-migrations.py

python3 -I ansible/roles/gateway-runner/tests/test-platform-octopool.py
```

The migration runner uses Cloudflare D1's query API with the unchanged SQL and
Wrangler-compatible receipt in one request per migration. Wrangler 4.147.0's
buildMigrationQuery/executeRemotely use the same framing. It validates the pinned
manifest, accepts only a known prefix, stops on failure, resumes without replay,
and verifies the final history. Never reset/recreate the DB, remove receipt rows,
or roll back additive schemas automatically. SQLite tests do not establish hosted
D1 timing or atomicity; live migration/acceptance is still required.

## Activation — parent-owned, gateway only

This source PR does **not** activate the relay. An operator plans it by hand on
the gateway after credentials exist; a plan grants no activation. Each
deployment is an explicit [manual gateway cut](../../docs/gateway-access.md#manual-deployment-cuts)
from selected reviewed main source, with its journal and coordinator slot.
Use only the existing admitted wrappers and retain their source/admission limits.

1. Verify existing Workers/D1/DO entitlement without upgrading or accepting spend.
   Stop for a supplier decision if the account lacks it.
2. Merge reviewed source with required checks. Install the reviewed fixed helper via
   sudo -n platform-role-self main. It is installed root-owned through existing
   platform_mint_scripts/sudo ownership; no shell or generic controller is granted.
3. Review a bootstrap plan: exactly the new Octopool state bucket and Actions-log
   bucket, no deletes. Apply through sudo -n platform-tofu apply tofu/bootstrap <main commit>.
4. Run sudo -n platform-octopool state-key main. It creates the state key from
   trusted main source and installs only encrypted material. Save stdout as
   secrets/tofu-state/octopool.sops.yaml. Retain that file through the normal PR route.
   A repeat returns the same encrypted key; it never rotates an existing key.
   Mint distinct state-only read/write keys and scoped provider keys with existing
   mint-token; first run each precise mint's --preflight. Apply needs Workers Scripts
   Write, D1 Write and the custom-domain permissions on arcforge.au; plan uses only
   read permissions. Validate exact permission group names at mint, no broad R2 grant.
5. Apply tofu/octopool with sudo -n platform-tofu apply tofu/octopool <main commit>
   and the defaults: no hostname, workers.dev/previews disabled, no cron before migrations.
6. Run sudo -n platform-octopool migrate main. Only this fixed job accepts migration
   effects; it fetches main's reviewed SQL, resolves the database from encrypted state,
   uses root-only apply credentials, takes existing role/stack locks and refuses an
   orphan active apply unit. No npm, caller SQL, path, ID or secret arguments.
7. Run sudo -n platform-octopool configure main after the dedicated apply file exists.
   The fixed job decrypts only the merged service and verifier custody files.
   It passes their exact fields and the dedicated OAuth client ID to place-key on stdin.
   No value enters argv, output or logs. It preserves the schema and hostname flags.
   It grants no private repository access and places no publication credential.
8. Place true on stdin for TF_VAR_schema_ready only after successful migrations,
   then TF_VAR_serve_hostname only after credential, client and entitlement gates.
   Reapply through platform-tofu. This enables the hourly minute-17 cron and
   octopool.arcforge.au, never workers.dev. These flags are operator assertions,
   not automatic proof; false is the default.
9. Run sudo -n platform-octopool register-identity main after the hostname gates.
   It registers only the approved App installation on arcforgelabs/openclaw through
   the upstream admin API. It reuses protected custody, rejects redirects and accepts
   no caller URL, payload or token. It emits no credential or response body.
   Keep upstream’s explicit empty policy unless a reviewed rule payload exists.
   An empty policy provides no content filtering; policy-load failures still close dispatch.
   Enroll each authorized caller separately.

## Dashboard access

`/dashboard` needs `dashboard_role = 'admin'`. Upstream's migration grants that role
only to its own maintainer, and no login or admin API can grant it. The fixed job
`sudo -n platform-octopool dashboard-admin main` grants it to the GitHub user IDs in
`DASHBOARD_ADMINS` in `scripts/octopool/migrate.py`. Each person must first run
`octopool login`. The job refuses unless it finds exactly one active Arc Forge caller,
then reads the role back. A repeat changes nothing. Change the list through review.
Removing an ID does not revoke the role.

## Live acceptance / completion gaps

Record discovery/health, unauthenticated denial, authenticated public read,
private-repository denial/local-only fallback, admin/caller separation, policy-load
failure closure, protected local publication with preserved writer identity,
real maintainer flow, cron/log health and refreshed no-change plan. Do not publish
policy rules, caller tokens, repository-sensitive audit details or credentials.
Do not call source delivery full deployment; #891 stays open until these pass.

Stop ingress by restoring serve_hostname=false through its protected input and
admitted apply; it removes only the custom-domain attachment. Retain D1, DOs and
R2 data. No destructive rollback, credential rewind or automated data restore.

## Team Gateway host routing

The team server role installs the verified Octopool client at
`/opt/arcforge/octopool/octopool` and manages one marked block in the existing
agent workspace AGENTS.md. It preserves the rest of the file. The instructions
select supported public reads in normal host work; no scheduler, PATH change,
repository-specific launcher, or new credential is required.

After the reviewed team server cut, start a fresh host Codex session in the enrolled
agent workspace. Ask for public repository metadata without specifying the
command, then verify that Codex loaded the managed block and used the stable
client. Record the successful response and client-filtered route/cache stats.
Cache hits prove body reuse, not avoided upstream requests. Verify private reads,
protected fresh exact-head checks and native Sessions-board reads separately.

For rollback, first remove the managed AGENTS.md block (same marker, state
absent) through a reviewed cut, then remove the stable symlink. Retain the
versioned executable and archive unless confirmed unused. No credentials,
relay state, or unrelated instructions should change.
