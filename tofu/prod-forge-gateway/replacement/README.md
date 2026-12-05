# One replacement build from WIN11-BARE

Scope: one NEW `prod-forge-gateway-next`, Sydney, 4GB, Ubuntu 26.04.
The old VPS and its state stay untouched. This is a separate root, not a
second workspace of the live stack. Do not initialize the parent directory.
No import, destroy, rename, cutover, shared credentials or live policy change.
Samuel's one-use exception permits this build and initial setup from WIN11-BARE.
Review, required CI, a named Deploy, scoped credentials and the required
physical approval must precede effects. A source merge alone does none of these.

## Human prerequisites (before apply)

- Samuel supplies a short-lived Linode token with Linodes and Firewalls
  Read/Write; other scopes off. Linode cannot restrict this create token to
  a not-yet-existing VPS. Its account-wide scope is a residual risk. Revoke it
  after the build. No old token or old encrypted state is needed.
- A tailnet Owner makes one non-reusable, non-ephemeral, preapproved auth key,
  expiry one hour, tagged ONLY `tag:gateway`. No OAuth client is needed.
  This tag has existing management reach; it is not an isolated staging tag.
  No gateway job or credential is enabled by joining. Do not claim tag isolation.
- WIN11-BARE must use Samuel's untagged `samuel@arcforge.au` tailnet identity
  (existing `group:operators`), or an already-admitted `tag:workstation` device.
  Source policy grants these TCP 2222 to `tag:gateway`. WSL must reach that
  Windows tailnet path. Verify current admission first. Do not add a tag or
  widen policy to fix a refusal. An Owner must resolve a missing admission.
- Samuel supplies a NEW random state passphrase (at least 32 characters) from
  approved private storage. Keep its recovery copy separate from the state.
  Human-local masked entry is supported below; no node secret injection exists.
- Keep a trusted Windows terminal and its required physical approval available.
  This source does NOT implement a Windows YubiKey approval adapter. The
  coordinator must verify the actual admitted physical ceremony before apply;
  do not replace it with a typed phrase, a marker or a success claim.
- Samuel must have a usable enrolled hardware SSH key on his trusted client
  before root is closed. Source installs only his existing PUBLIC primary and
  backup keys. No old private key is copied.

## Prepare in WSL (root's Linux home, never /mnt/c)

These commands run on WIN11-BARE, not the old gateway. WSL needs only git,
Python 3, curl, tar and OpenSSH. Fetch the reviewed main commit through the
existing source checkout workflow. Use no independent clone of an existing repo.
Set `SHA` to its full reviewed main SHA. Record SHA, target and Deploy first.
Run interactively with shell tracing OFF. Never send private files or logs to chat.

```bash
set -euo pipefail
set +x
umask 077
export SHA=FULL_REVIEWED_MAIN_SHA
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]]
git merge-base --is-ancestor "$SHA" origin/main
export TASK=$(mktemp -d "$HOME/gateway-next.XXXXXX")
git archive --format=tar "$SHA" > "$TASK/source.tar"
mkdir "$TASK/source" "$TASK/bin"
tar -xf "$TASK/source.tar" -C "$TASK/source"
export ROOT="$TASK/source/tofu/prod-forge-gateway/replacement"
export TF_DATA_DIR="$TASK/tofu-data"
unset TF_WORKSPACE TF_CLI_ARGS TF_CLI_ARGS_init TF_CLI_ARGS_plan TF_CLI_ARGS_apply
unset TF_ENCRYPTION TF_CLI_CONFIG_FILE
# User-local OpenTofu, NOT Windows Terraform. Pin from versions.yaml.
curl -fsSL https://github.com/opentofu/opentofu/releases/download/v1.13.1/tofu_1.13.1_linux_amd64.tar.gz -o "$TASK/tofu.tar.gz"
printf '378ada19d4bc70c43732004e8159be771b23b9a5afdf059e5f8a2b3fa2c70a69  %s/tofu.tar.gz\n' "$TASK" | sha256sum -c -
tar -xzf "$TASK/tofu.tar.gz" -C "$TASK/bin" tofu
# New, passphrase-protected temporary transport key. No agent forwarding.
ssh-keygen -t ed25519 -f "$TASK/bootstrap" -C gateway-next-one-build
python3 - <<'PY'
import getpass, hashlib, json, os
from pathlib import Path
p = Path(os.environ['TASK'])
values = dict(source_commit=os.environ['SHA'],
              archive_sha256=hashlib.sha256((p/'source.tar').read_bytes()).hexdigest(),
              bootstrap_public_key=(p/'bootstrap.pub').read_text().strip())
for name in ('linode_token', 'tailscale_authkey', 'state_passphrase'):
    values[name] = getpass.getpass(name + ': ')
(p/'inputs.json').write_text(json.dumps(values))
(p/'inputs.json').chmod(0o600)
PY
test ! -e "$TASK/replacement.tfstate"
"$TASK/bin/tofu" -chdir="$ROOT" init -input=false -lockfile=readonly -var-file="$TASK/inputs.json" -backend-config="path=$TASK/replacement.tfstate" > "$TASK/init.log" 2>&1
"$TASK/bin/tofu" -chdir="$ROOT" plan -input=false -var-file="$TASK/inputs.json" -out="$TASK/build.plan" > "$TASK/plan.log" 2>&1
"$TASK/bin/tofu" -chdir="$ROOT" show -json -var-file="$TASK/inputs.json" "$TASK/build.plan" > "$TASK/plan.json"
python3 "$TASK/source/scripts/gateway/replacement-plan-check.py" "$TASK/plan.json"
```

The saved state AND saved plan use enforced OpenTofu encryption from the
first write. The JSON projection, input file and provider logs are NOT encrypted;
they stay in this private task directory. Do not enable debug logs.
Inspect the private plan locally. It must have empty prior state and only the
two creates. The guard rejects existing resource actions, imports and drift.
A backend path reused from another build is forbidden, even if its plan is empty.

After actual physical approval for THIS source/target/plan, run once:

```bash
"$TASK/bin/tofu" -chdir="$ROOT" apply -input=false -var-file="$TASK/inputs.json" "$TASK/build.plan" > "$TASK/apply.log" 2>&1
# Exit 0 is required; exit 1 or 2 stops this cut without another apply.
"$TASK/bin/tofu" -chdir="$ROOT" plan -input=false -detailed-exitcode -var-file="$TASK/inputs.json" > "$TASK/post-plan.log" 2>&1
```

A timeout or failed apply is NOT a reason to rerun. Preserve the directory and
reconcile provider/state facts under the same Deploy. Never run state import,
state removal or a fresh apply directory to recover an uncertain create.

## Initial setup on the fresh host

Wait for cloud-init and the tailnet join. Obtain the NEW host's SSH host-key
fingerprint through Linode's authenticated console. Pin that key in a separate
`$TASK/known_hosts` file; never trust ssh-keyscan by itself or accept-new here.
The public firewall stays closed. The template reuses the existing firstboot
Tailscale package fingerprint check, port 2222 and no Tailscale SSH.

```bash
SSH_OPTS=(-p 2222 -i "$TASK/bootstrap" -o IdentitiesOnly=yes -o ForwardAgent=no -o ControlMaster=no -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$TASK/known_hosts")
# scp -O uses the remote scp process; -P is scp's port option.
scp -O -P 2222 -i "$TASK/bootstrap" -o IdentitiesOnly=yes -o ForwardAgent=no -o ControlMaster=no -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$TASK/known_hosts" "$TASK/source.tar" root@prod-forge-gateway-next:/root/platform-source.tar
ssh "${SSH_OPTS[@]}" root@prod-forge-gateway-next 'cloud-init status --wait' > "$TASK/firstboot.log" 2>&1
ssh "${SSH_OPTS[@]}" root@prod-forge-gateway-next /usr/local/sbin/platform-gateway-first-install > "$TASK/setup.log" 2>&1
```

Cloud-init installs the reviewed owner (0700) and archive identity (0600),
under root-controlled parents. The owner refuses other hostnames, existing
installations, wrong custody, altered archives and reuse. It verifies git's
archive commit header and its own exact reviewed bytes before loading code.
It runs the existing gateway role and calls the role owner's `finish_install`:
actual installed bytes/modes must match before initial source activation. It
writes NO full-role success receipt while root closure is pending. A floor
or a copied receipt is never substituted. Ubuntu's signed
bootstrap Ansible installs on the NEW host only; the role owns later pinned tools.
All Platform routine jobs stay OFF, including reporting timers and OpenBao.
No deployment keys, provider keys, old SOPS key or GitHub App key are imported.
The role does not install old encrypted passphrases in its runtime key folder;
the reviewed source archive still contains the repository ciphertext.

## Stop point: do not call this a finished replacement

Initial setup deliberately retains the temporary root SSH key. Now test a
FRESH `samuel` login from his trusted native hardware-key client, with PIN/touch,
strict host trust, no multiplexing and no forwarding. Qualify Ubuntu 26.04's
native SSH/sudo/audit admission as required by `docs/gateway-access.md`.

**Currently blocked:** the normal exact-source role owner needs a new GitHub
App credential, new gateway secret custody and its real exact-role physical
approval service. This build does not create those owners. Do not invent a
root-close command, forge a sitting, copy old credentials or enable live jobs.
Once those prerequisites have their own reviewed setup and acceptance, use the
existing `sudo -n platform-role-self SHA` at the SAME reviewed SHA. That normal
run closes root, removes the temporary authorized key, and verifies activation.
Revoke/remove the temporary client key only after the legitimate route works.
Source preparation proves no live installation, hardware turn or provider effect.

Before ANY service transfer, migrate this independent encrypted state to a
NEW durable backend with its own credentials and lock. Keep both copies until
a read-back decrypts with the new passphrase and an unchanged plan proves the
same replacement IDs. Migration needs a reviewed backend change; no runnable
migration is claimed here. Never reuse the old bucket, passphrase or state.
Keep all jobs off and the old VPS untouched until separate service-transfer approval.

## Focused proof

```bash
python3 -B scripts/gateway/test-replacement-build.py
cd tofu/prod-forge-gateway/replacement
tofu init -backend=false -input=false
tofu test -json -verbose > /tmp/gateway-replacement-plan.jsonl
python3 tests/plan-contract.py /tmp/gateway-replacement-plan.jsonl
```

Mocks prove source contracts only, not Linode image/metadata limits, tailnet
admission, Tailscale key properties, SSH authentication or a live role run.
