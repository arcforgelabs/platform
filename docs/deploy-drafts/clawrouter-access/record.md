# Draft Deploy: ClawRouter Access locks (#1173, tofu/clawrouter-access)

Not an active record or approval. Run it in the order's journal on the gateway
(docs/gateway-access.md, "The order and the journal") at reviewed merged main.
Replace every uppercase placeholder with observed values before preflight.

### Target
prod-forge-gateway; tofu/bootstrap (one state bucket); tofu/clawrouter-access;
Cloudflare Access apps on clawrouter.arcforge.au. No box, no customer host. The
router Worker is unchanged.

### Change
Two Access apps and two Access objects as code: the dashboard paths and
/v1/admin admit only the staff gateway's service token. No person signs in
from the internet (Samuel, 13 Nov: only the staff Keycloak and its security
gateways reach router admin). Model calls keep
the per-box router key and get no Access app. The gateway's router job
(`platform-clawrouter`, #1167) reads the new service token from the stack's
outputs at each run; no file on the gateway holds a copy.

### Gates before this record opens
1. #1173 inventory. Arc's anonymous read (13 Nov 21:52 UTC) shows that Access
   already sends /dashboard/home and /v1/admin/policies to an Access login, so
   at least one hand-built app is on the host; /v1/models gets the router's own
   401. Arc's authenticated read is blocked (Cloudflare browser check). This
   stack's plan now does that read itself: output `access_apps_on_host` (id,
   name, paths, policy names, no secret) and check `no_hand_built_app_on_host`.
   This gate is met at step 4: each app in that list gets its fate here, an `import`
   block in this stack, or a delete in step 7. No app may stay on a /v1 model
   path.
2. The router's configured Access audience for the new apps is known (its
   owner sets PEOPLE_AUD and ADMIN_AUD after step 5).

### How it will be applied
NOT RUN. Run the steps in this order; each step needs the one before it:
1. `sudo -n platform-tofu plan tofu/bootstrap`, then apply: exactly 1 add (the
   `arcforge-platform-tfstate-clawrouter-access` bucket), 0 change, 0 destroy.
2. `sudo -n platform-tofu new-state-key tofu/clawrouter-access`.
3. Mint the stack's plan and apply tokens for its bucket and Access only, with
   `--ttl 90d` and the gateway's addresses (register row
   `clawrouter-access-stack`). YUBIKEY: one staff-approve sign-in, batched with
   other morning mints.
4. `sudo -n platform-tofu plan tofu/clawrouter-access`: exactly 4 adds (service
   token gateway, policy gateway, app people, app admin), plus
   any imports named in gate 1; 0 change, 0 destroy. Copy the
   `access_apps_on_host` list (names and IDs only) into this record. If check
   `no_hand_built_app_on_host` warns, stop: add the import blocks or delete
   steps by pull request, then plan again.
5. `sudo -n platform-tofu apply tofu/clawrouter-access <main commit>`. YUBIKEY: Samuel's
   approval of the apply.
6. No hand step for the service token: `platform-clawrouter` reads
   `gateway_access_client_id` and `gateway_access_client_secret` from the
   stack's outputs at each run (a pipe, never a screen or log). Set register
   row `clawrouter-gateway-access-token` to live with made and expires dates.
7. Router owner sets the new audience values; delete each old app named in
   gate 1.

### Proof
- No token: /dashboard and /v1/admin are refused, with no sign-in page.
- A box router key on /v1/admin: refused by Access.
- `platform-clawrouter` reads /v1/admin/policies: 200 (after the ClawRouter
  activation Deploy record places the router's admin token).
- A box model call on /v1 with its router key: unchanged.

### Result
NOT RUN.
