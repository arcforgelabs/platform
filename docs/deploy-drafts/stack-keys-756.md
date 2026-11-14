# Draft Deploy record and queue — #756

Not an approval or runnable queue: assign real issue numbers and exact main
heads after review. Separate from #742/#743 and customer jobs.

## Deploy record draft

### What changes
Install stack credential reader/placement source, KV v2 mount and narrowly
scoped Agent identity on prod-forge-gateway; no stack cutover yet.
### Where
prod-forge-gateway; existing OpenBao cluster, after HA gates #742/#743.
### Source
The reviewed #756 PR/head and a subsequent per-stack cutover PR.
### Commands
sudo -n platform-role-self main; existing approved OpenBao staff ceremony
and Agent enablement main change; then approved place-key --openbao or
place-key --migrate-openbao for each named plan/apply file.
Commands use main, never a widened saved rule or a root shell.
### Result/gate
Read policy + one-use wrapping negative controls; gateway unit denial of
apply/other-stack reads and Agent files; both credential modes accepted;
post-cutover plan empty. Record evidence/commit, no values.
### Undo
Disable selected cutover via reviewed main change only after comparing key
versions. Never silently use a stale file after a failed Bao read. Reinstall
last reviewed source with a new approved Deploy step if necessary. No delete.

## Deploy queue draft

Copy into the native Deploy queue form as TOML, replacing placeholders:

    queue = 0 # actual queue issue required; not preflight-ready
    mode = "queue"
    [[job]]
    id = "stack-reader-install"
    record = 0 # actual Deploy record required
    commands = ["sudo -n platform-role-self main"]
    files = ["ansible/roles/gateway-runner/", "ansible/roles/openbao-agent/", "scripts/openbao/configure-staff.sh", "scripts/openbao/policies/stack-key-reader.hcl"]
    deletes = []
    resources = []
    key_scopes = []
    key_reads = []
    sign_ins = 0
    hand_steps = ["Wait for reviewed HA gates; Agent stays disabled until separate approved enablement"]
    [[job]]
    id = "one-stack-migration"
    record = 0
    commands = ["sudo -n place-key --migrate-openbao plan/STACK.env", "sudo -n place-key --migrate-openbao apply/STACK.env"]
    files = ["scripts/gateway/place-key", "scripts/cloudflare/mint-token", "scripts/openbao/policies/platform-gateway.hcl"]
    deletes = []
    resources = []
    key_scopes = []
    key_reads = ["kv-admin/data/platform/stack-write", "kv-admin/data/platform/stack-write"]
    sign_ins = 1
    hand_steps = ["One staff-approve batch for two sentinel reads; then reviewed cutover and empty-plan proof"]

Run queue-check and input-only preflights after replacing placeholders. No
delete is bundled. Name each old envfile and OAuth client in a later queue
only after cutover/consumer proof. Samuel's own typed go remains required.
