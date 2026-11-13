# Draft Deploy: ClawRouter Access locks (#1173, tofu/clawrouter-access)

Not an active Deploy record or approval. Copy it into its own issue with
.github/ISSUE_TEMPLATE/deploy_record.yml; fill Source with reviewed merged main.
Replace every uppercase placeholder with observed values before preflight/go.

### Target
prod-forge-gateway; tofu/bootstrap (one state bucket); tofu/clawrouter-access;
Cloudflare Access apps on clawrouter.arcforge.au. No box, no customer host. The
router Worker is unchanged.

### Change
Two Access apps and three Access objects as code: the dashboard paths admit only
Arc Forge sign-in members of the router admin group who used a hardware security
key; /v1/admin admits the gateway service token or that rule. Model calls keep
the per-box router key and get no Access app. Then the gateway's admin.json gets
the new service token (#1167 reads it).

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
2. Deploy #1191 (tofu/keycloak access levels, #1187 and #1190) is applied
   and verified, with Samuel in `var.clawrouter_admins`. Proved names (Keycloak 26.8.1): group path
   `/clawrouter-admins` in `group_paths`; `amr` contains `hwk` after a security
   key sign-in. The first sign-in that adds a key carries only `pwd` and is
   refused once.
3. Proof with a test person: a code app sign-in is refused, a security key
   sign-in in the group is admitted, a security key sign-in outside the group
   is refused (Access "Test" or a staging app on another path).
4. The router's configured Access audience for the new apps is known (its
   owner sets PEOPLE_AUD and ADMIN_AUD after step 5).

### How it will be applied
NOT RUN. Order, one gateway job at a time:
1. `sudo -n platform-tofu plan tofu/bootstrap`, then apply: exactly 1 add (the
   `arcforge-platform-tfstate-clawrouter-access` bucket), 0 change, 0 destroy.
2. `sudo -n platform-tofu new-state-key tofu/clawrouter-access`.
3. Mint the stack's plan and apply tokens for its bucket and Access only, with
   `--ttl 90d` and the gateway's addresses (register row
   `clawrouter-access-stack`). YUBIKEY: one staff-approve sign-in, batched with
   other morning mints.
4. `sudo -n platform-tofu plan tofu/clawrouter-access`: exactly 5 adds (policy
   admins, service token gateway, policy gateway, app people, app admin), plus
   any imports named in gate 1; 0 change, 0 destroy. Copy the
   `access_apps_on_host` list (names and IDs only) into this record. If check
   `no_hand_built_app_on_host` warns, stop: add the import blocks or delete
   steps by pull request, then plan again.
5. `sudo -n platform-tofu apply tofu/clawrouter-access`. YUBIKEY: Samuel's
   approval of the apply.
6. Write `gateway_access_client_id` and `gateway_access_client_secret` into
   `/etc/arcforge/secrets/platform/clawrouter/admin.json` (root only, 0600),
   never to a screen or log. Set register row
   `clawrouter-gateway-access-token` to live with made and expires dates.
7. Router owner sets the new audience values; delete each old app named in
   gate 1.

### Proof
- No key: /dashboard redirects to Arc Forge sign-in; /v1/admin is refused.
- A box router key on /v1/admin: refused by Access.
- Code app sign-in on /dashboard: refused. Security key sign-in in the group:
  admitted, dashboard loads.
- `platform-clawrouter` reads /v1/admin/policies with admin.json: 200.
- A box model call on /v1 with its router key: unchanged.

### Result
NOT RUN.
