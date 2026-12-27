# Stack keys in OpenBao (#756)

A stack's keys are the provider keys that `platform-tofu` gives to OpenTofu
for one stack: its plan keys (read-only) and its apply keys. Today each set
is a root-only key file on prod-forge-gateway
(`/etc/arcforge/secrets/platform/plan|apply/<stack>.env`). This document is
the contract for holding them in OpenBao instead.

**State: source only. Nothing is switched.** No stack reads OpenBao, the
gateway has no stack-key Agent, and no key was moved. Each of those is its
own reviewed change with a journal and Samuel's own typed go, after the
failover fix (#1168).

## Staff database preview (#2755)

This optional path is inactive. It cannot apply a plan. It requires the
gateway Agent and two separately reviewed plan mappings. Follow the
enrolment and key placement process below before switching either mapping.

| Mapping | Permitted inputs |
|---|---|
| `staff-runner` | Only `RUNNER_CLIENT_ID` and `RUNNER_CLIENT_SECRET` for the Console runner service |
| `staff-cloud-preview` | Customer plan inputs for the selected box, including backend access and read-only provider credentials |

Both profiles are plan-only. The cloud profile requires exactly
`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `CLOUDFLARE_API_TOKEN`,
`TF_VAR_gateway_ssh_public_key`, `TF_VAR_linode_token`,
`TF_VAR_tailscale_oauth_client` and `TF_VAR_vultr_api_key`. The reader enforces this narrower profile.
Use only the separate `prod-forge-gateway-preview` identity for this map.
Its `staff-preview-reader` policy reads those two exact plan paths and
allows renewal of its own certificate and management of its own token.
It has no default policy, proxy, template, extra token reader or apply access.
The existing shared reader retains its broader permissions. The new policy
limits the preview login only. It cannot restrict other existing principals.
### Console read-only identity

The order runner keeps its own write-capable token. Never copy that token
into the preview profile. The Console switch `staff_preview_api` defaults
to false and also requires the order API. It creates a separate Access
application, policy and service token for `/api/runner/staff-preview`.
The Worker checks both the preview audience and client ID. Only GET with
an exact request ID and matching account header can read the record.
The ordinary Staff reporting route remains POST-only.

Keep previews paused while deploying the matching Worker and runner.
Existing paid orders do not use the preview route. Check the live Access
application and service token identities and record their expiry before
placement. Verify that the preview identity cannot post a result or
list orders. Never use a live write as a negative test.

The root-only `platform-console staff-preview-token <exact main SHA>`
mode requires the active installed source. It selects only the sensitive
`staff_preview_api_token` pair, checks that neither field matches the order
token, then sends the pair over private stdin for one Staff-approved initial
placement. It cannot replace an existing pair. Reconcile an uncertain write
before retrying. Only the enrolled hardware operator `samuel` on the original production
gateway gets this exact command, with direct jobs, Agent and preview-only
mode all enabled. It requires a private terminal, an exact installed SHA
and the existing Staff approval for the OpenBao write. No file, alternate
target, replacement option or generic placement command is permitted.
Record the exact reviewed source and placement result in the deployment
journal. A missing approval or uncertain result is a stop, never a retry.

### Preview enrollment is off

The source marker identifies the preview login. Inventory remains off. Before
activation the Staff owner must record a separate reviewed journal. Verify
the gateway has no existing Agent, certificate, token or mapping to replace.
The two identities use the same Agent service and token sink. They cannot
run together. Stop on a conflict and reconcile it with the current owner.

1. Queue enrollment with the gateway deployment owner. General Staff setup
   does not install this login. The marker identifies the exact machine.
   The owner needs separate authority for the existing machine CA read
   and the three named objects below. A Staff login alone is insufficient.
   Use only the admitted deployment route with reviewed source. The installer
   grants no access and creates no admin session. Do not use the recovery kit
   or a writer pilot for this job.
   - Use `scripts/openbao/enroll-staff-preview.py` in `check` mode to confirm
     the CA is readable and all three destinations are absent. This does
     not prove write access. A failed read is a stop.
   - The owner must serialize `install` against all other policy and role
     writers through final readback. These endpoints have no atomic
     create-only guarantee. Install reads and verifies the policy
     `staff-preview-reader`, the PKI role `prod-forge-gateway-preview` and
     the certificate login of the same name. No credential is issued.
     Stop on any partial result. Record which objects exist and have the
     owner reconcile them before any retry. Never remove a prior object.
   - Verify the role's machine name, exact policy, one-hour token cap and
     absence of default or inherited policies before use.
2. For a separately reviewed gateway install, select both
   `platform_stack_keys_agent_enabled` and `platform_stack_keys_preview_only`
   as true with an empty source map. Check the certificate and login.
3. After approved placement, select exactly the two plan mappings above.
   Neither a partial map nor a shared map is admitted. Verify allowed reads,
   forbidden reads and live service authentication before a preview.

To stop, disable the job and clear the map. Removing the marker or setting
an inventory switch to false does not revoke a login, stop an existing
Agent or remove a certificate. Handle those with the enrollment owner and
verify revocation separately. Never fall back to shared keys.

### Plan inputs

Use the existing Staff-approved OpenBao placement route for initial enrollment.
`place-key --openbao plan/staff-runner.env RUNNER_SERVICE` accepts the dedicated
Console service JSON on private stdin with exactly `client_id` and
`client_secret`. One versioned write places both fields together.
`place-key --openbao plan/staff-cloud-preview.env TF_VAR_gateway_ssh_public_key`
reads only the installed customers-deploy public key. Neither command
authorizes a new operator route. Use the existing read-only mint and placement
owners for the provider inputs, including the paired R2 credentials. Check
the per-workspace state lockfile permissions and the separate SOPS identity.
Do not use generic migration or mint overrides (`--set`) for these profiles.
The reader checks the stored public key against the installed public file
on every cloud read. Verify the private key pairing separately. Omit state
passphrases, `PLAN_REFRESH`, other providers and customer overrides.

An admitted root installation check may run the installed
`platform-stack-keys --check-staff-preview`. It reads both plan objects
through the same Agent as the runner, prints no values, and stops at the
first unreadable profile. It grants no new gateway command. Success checks
object shape and readability only. Verify actual service authentication,
read-only provider privileges, key identity, state access and the exact plan
separately before any use. Never switch the shared customers stack for this.

Missing mappings, an unavailable Agent or a refused read stop the preview.
There is no local provider file fallback. The regular customer stack and
paid orders retain their current credential sources. State decryption
and the existing Keycloak ownership check retain their own credentials.

The installed Staff entry point still compares an independent reviewed
approval with main and checks its open deployment journal. A preview
approval uses `database_request`, `staff_request` and `preview_only` set
to true, `active` false, empty quotes and a single `box_id`. Its
`request_sha256` binds the compact JSON array of request ID, account,
recipient ID, agent name and proposed box ID in that order. No recipient,
slot map or customer YAML is supplied in the approval. This first step
still needs approval metadata in source. Never commit customer rows,
credentials, private plan files or live examples.

The verified runner reads the exact request and account from Console,
checks the current Owner and renders a private first-box file before the
job locks its source. Only init, plan and show for that box are allowed.
The temporary checkout and saved plan are removed on normal exit.
Before enabling purchases, move approval metadata to an independent
runtime approval record and ensure fresh gateway, Console, monitoring,
restore and rebuild jobs recover the same inventory from durable records.
A missing database row must never be interpreted as a deletion.

## Where the keys are

| What | Where |
|---|---|
| A stack's keys | KV v2 mount `kv-platform`, one object for each of `stacks/<stack>/plan` and `stacks/<stack>/apply`: environment names to one-line text values. API paths add `/data/` after the mount |
| The write rule | The mount has `cas_required`: each write names the version it read |
| State passphrases | Not here. They stay SOPS files (`secrets/tofu-state/`) |
| The approval marker | `kv-admin/platform/stack-write`: a read of it needs one staff approval. It holds no key |

## How a run reads them

1. main names the switched stacks: `platform_stack_key_sources` in the
   gateway-runner role, `<stack>: openbao`. The role writes them to
   `/etc/arcforge/platform/stack-key-sources.json` (names only). With no
   switched stack there is no file, and `platform-tofu` reads key files
   exactly as before.
2. `platform-tofu` (`credentials`) calls root's `platform-stack-keys <plan|apply>
   <stack>` for every stack while that file exists.
3. For a switched stack the helper reads `kv-platform/data/stacks/<stack>/<mode>`
   over HTTPS from the voters in the map (the first one that answers), with the
   token of the gateway's own OpenBao Agent. It admits the whole object or nothing: only the
   names that `platform-tofu` allows, each value one line of text.
4. The keys go to the same root-only file in `/run` that held a copy of the
   key file, and the run goes on unchanged. Every job type is served: a plan
   in its throwaway unit, apply, destroy-target, output, the order runner and
   reviewed apply (saved plans), and a box's own workspace.
5. **A switched stack never reads its old key file.** A sealed or unreachable
   OpenBao, a refused read, a bad object or a missing token stops the run. A
   server fault is tried three times; a refusal is final.

A plan unit gets nothing new: no token, no certificate and no network path to
OpenBao. It gets the plan keys as a systemd credential, as it does today.

### The shared reader's identity

When enabled without preview-only mode, the gateway uses the machine name
`prod-forge-gateway-stacks` (the `openbao-agent` role, included by the
gateway-runner role when `platform_stack_keys_agent_enabled` is true). It
never uses the gateway's privileged certificate (`platform-gateway`).

- Policy `stack-key-reader`, with no default policy: read
  `stacks/+/plan` and `stacks/+/apply`, renew its own certificate, and look
  up, renew and revoke its own token. No write, no list, no other mount, no
  new token. The token lives one hour at most.
- The token file `/run/openbao-agent/token` has no reader group members: only
  root reads it. The Agent role refuses this identity with a token reader,
  with a secret template, on another host, or with any other policy set.

### Why the read is not response-wrapped

Draft #771 wrapped each read and unwrapped it inside the unit. That design is
not used:

- Root holds the Agent token, so wrapping hid nothing from root.
- The unit then needed a network path to the OpenBao host. Pull request code
  runs in that unit; the direct read gives it no such path.
- The newer root jobs apply a saved plan from a host path (order runner,
  reviewed apply, box workspaces). A unit that runs from a tar stream cannot
  serve them.

### Limits to know before a switch

- The shared reader's token reads the plan and apply keys of every stack. Root on
  the gateway can read all of them, as root can read every key file today.
- The keys are in a root-only file in `/run` (memory) for the length of the
  run, as today.
- The map names every Raft voter (the same list as the Agent role). The
  helper asks the next voter when one is down or sealed, and an unsealed
  standby sends the read on to the leader. The token still comes from the
  Agent: with no voter in reach, or with the cluster not able to fail over
  (#1168), a switched stack cannot plan or apply. The Agent's loopback proxy
  is off on the gateway: nothing there uses it.
- A switch moves a stack's `platform-tofu` reads only. Some tools read or
  write a key file themselves (`platform-console`, `platform-gateway-widgets`,
  `platform-octopool`, `platform-order-setup`, `platform-retire-worker`,
  `platform-testbox`, the Keycloak and staff Keycloak scripts,
  `team-tunnel-proof`). Their stacks are in `platform_stack_keys_file_only`,
  and the role refuses to switch one. Change the tool, then take the stack off
  the list in the same change.
- A tool that takes the key file as an argument refuses a switched stack when
  it runs: `--env-file` of both mint-token scripts (so `platform-stack-setup`
  too), `vultr-place-keys`, and `place-key` (a line, and the source of
  `--copy`). Such a stack gets its keys with `--openbao-path` or
  `place-key --openbao`. `vultr-place-keys` has no OpenBao route yet: a stack
  with a Vultr key from it stays on its file until it has one.
- The promise "never reads its old key file" is a promise of the installed
  tools. A role run (full or `tools`) from a commit before this change, or a
  full run from a commit that no longer lists the stack, puts the gateway back
  on that stack's key file. After the old file is deleted, such a run stops
  with "no key file" and reads nothing.
- With the Agent on, each role run signs in to OpenBao with the Agent's
  certificate. This step is the last one of the role: with OpenBao down, a full
  run installs every other part and then ends red, and a `tools` run is
  refused (its check run fails). Use a full run then.
- `platform_stack_keys_agent_enabled: false` does not stop an Agent that
  runs. To take the Agent away is its own reviewed change.
- `prod-forge-openbao` is never switched (the role refuses it). That stack
  builds the OpenBao servers: with its keys in OpenBao only, a lost OpenBao
  could not be built again. Its two key files stay, as the recovery copy.
- A job with a key file of its own (`gateway-widgets-job/bootstrap.env`,
  `order-setup-job/bootstrap.env`) keeps that file when its stack is
  switched: the file holds the job's narrower key, not the stack's.
- A stack whose key file holds `GITHUB_APP_PERMISSIONS` stays on its file:
  that line is a mint descriptor, not a key, and has no OpenBao form.

## Placing, minting and migrating

Every write is one check-and-set merge by one writer (`cas_write` in
mint-token): a single HTTP attempt with no retry and no redirect, a version
receipt, and a readback when the answer is lost.

- **`place-key --openbao plan|apply/<stack>.env NAME [--replace]`** reads the
  value on stdin. It follows every rule of a key file line (which names exist,
  which stack a name may go to, apply-only names, the form of the value), then
  asks for one staff approval (the marker read), then writes. A check that
  fails asks for no approval. A `TAILSCALE_OAUTH_CLIENT_SECRET` places its
  client ID in the same write. `place-copied --openbao` uses this route.
- **`place-key --migrate-openbao plan|apply/<stack>.env`** copies one key file
  into a new path (`cas=0`). It never deletes, overwrites or prints, and the
  old file stays. `--preflight` checks the names and the file with no value
  read and no API call. The folder lock covers the file read only, not the
  approval wait.
- **`place-key <target> NAME`** (a key file line) is refused for a switched
  stack: nothing would read it.
- **`mint-token mint ... --openbao-path kv-platform/stacks/<stack>/<plan|apply>`**
  adds the new token's names beside the names the path holds. A name that is
  already there is refused and the new token is deleted. Only rotation
  replaces a name. A name or a `--set` value that the reader would refuse stops
  the run before the token request.
- **Rotation** (`openbao_stacks` in `docs/secrets/cloudflare-rotation.toml`):
  for a listed stack the OpenBao paths are the owner, and its kept key files
  in `plan/` and `apply/` are not read or changed. List a stack there in the
  same change that switches it: rotation stops, with no change, while that
  list and the gateway's cutover map name different stacks.

**The approval is a script rule, not a server rule.** The gateway's
privileged certificate can write the stack paths directly; OpenBao does not
tie the marker read to the write. A server-side control group on the write
paths is a separate design.

### When a write is not known to have landed

| Outcome | What the script does |
|---|---|
| The server refused this one attempt (wrong version, no permission) and the path is unchanged | Nothing was written. mint-token deletes the new token. Exit 1 |
| The answer was lost, and the readback shows the new values at a higher version | The write landed. Success |
| Anything else: no readback, a changed version, a different object | Not known. The new token is **kept**, the report names it, and mint exits 4. place-key says the key may be placed. Read the path's version before any retry or revoke |

mint's exit 3 still means a token can exist with no home, and a caller may
answer it with a revoke. Exit 4 is never answered with a revoke. Two writers
on one path: the second one's refusal arrives with a changed version, so it
is exit 4 for that writer.

A log writer (`TF_VAR_push_*`) is an outside consumer. Rotation reports
`consumer_delivery_required` and exits 3 for it without a mint, a swap or a
revoke: its own job changes both stream destinations and proves delivery
first.

## The switch of one stack

1. **Install, all off.** A role run from main installs the tools. No stack
   is switched and the Agent is off.
2. **Staff ceremony.** `platform-openbao staff` makes the mount, the reader
   policy, the certificate role and the marker.
3. **Agent on.** A reviewed change sets `platform_stack_keys_agent_enabled`.
   The next role run issues the certificate and starts the Agent. Record the
   certificate's dates in the register.
4. **Keys in.** Migrate both key files of the stack, or place each name. The
   files stay.
5. **Switch.** A reviewed change sets `<stack>: openbao`, lists the stack in
   `openbao_stacks`, and updates its register rows. After the role run, a plan
   of the stack must show no change, and a run with OpenBao refused must stop.
6. **Delete the old files.** Later, a named delete of each file with Samuel's
   own approval. Revoke an old provider key only after its consumers moved.

Undo before step 6: a reviewed change takes the stack out of
`platform_stack_key_sources`. Compare the key versions first: the file can be
older than the OpenBao path.

## Proof, and what has none yet

- `ansible/roles/gateway-runner/tests/test-platform-stack-keys.py`: the real
  `credentials()` of platform-tofu never falls back for a switched stack; the
  helper's admission, exact path and transport rules; the file-only list; the
  role's own map tasks, run by ansible-playbook.
- `scripts/openbao/test-local.sh` (a real OpenBao 2.7.1): the reader's token
  reads plan and apply and is refused a write, a delete, a list, another
  mount and a new token; the helper reads over verified HTTPS.
- `scripts/openbao/test-agent-admission.py`: the Agent role admits the reader
  only on the gateway, with its one policy.
- `scripts/cloudflare/test-bao-cas-cli`: the pinned CLI makes one write
  attempt and never replays a redirect.

No live proof exists: the Agent on the real gateway, a read during a voter
failure, a no-change plan after a switch, or a rotation that reaches its
consumers. No live key was touched.
