# Draft Deploy record and queue: stack keys in OpenBao (#756)

Not an approval and not a queue that can run. It is the shape of the first
two jobs. The one Deploy record for the whole key move gets real issue
numbers, exact main commits and every stack, path and named delete in order,
after the failover fix (#1168) passes. Samuel's own typed go starts it.

## Deploy record draft

### What changes
1. The gateway tools of this change are installed, all off: no stack is
   switched and the stack-key Agent is off.
2. The staff ceremony makes the `kv-platform` mount (check-and-set required),
   the `stack-key-reader` policy, the `prod-forge-gateway-stacks` certificate
   role and the approval marker.
3. A reviewed change turns the stack-key Agent on; a role run issues its
   certificate and starts it.
4. For each named stack: both key files are copied into OpenBao, then a
   reviewed change switches the stack.

### Where
prod-forge-gateway and the existing OpenBao cluster.

### Source
The merged commit of this change, then one reviewed commit for the Agent and
one for each stack's switch.

### Commands
`sudo -n platform-role-self <main commit>`; `sudo -n platform-openbao staff
<main commit>` with the staff ceremony; for each stack
`sudo -n place-key --migrate-openbao plan/<stack>.env` and the same for
`apply/`. Commands take main. No saved rule widens and no root shell is used.

### Result and gate
- The reader's token reads only stack plan and apply paths, and holds only
  `stack-key-reader` (the Agent role's own check).
- A plan unit reaches neither the token file nor `/etc/openbao-agent`.
- After a stack's switch: its plan shows no change, and a plan with the
  Agent stopped stops with no read of the old key file.
- Record the evidence and the commits. No value is recorded.

### Undo
Before the old files are deleted, a reviewed change takes the stack out of
`platform_stack_key_sources`; compare the key versions first. No delete is
part of this record's first jobs.

## Deploy queue draft

Copy into the Deploy queue form as TOML and replace each placeholder:

    queue = 0 # the real queue issue; not ready for preflight
    mode = "queue"
    [[job]]
    id = "stack-keys-install"
    record = 0 # the real Deploy record
    commands = ["sudo -n platform-role-self main"]
    files = ["ansible/roles/gateway-runner/", "ansible/roles/openbao-agent/", "scripts/gateway/place-key", "scripts/cloudflare/mint-token"]
    deletes = []
    resources = []
    key_scopes = []
    key_reads = []
    sign_ins = 0
    hand_steps = []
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
    hand_steps = ["One staff-approve batch for the two marker reads"]

Run queue-check and the input-only preflights after the placeholders are
real. No delete is in these jobs: each old key file and each old provider key
is a named delete later in the one record, after the switch has its proof.
