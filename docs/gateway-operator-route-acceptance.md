# Certificate operator acceptance (#781)

Companion: [implementation and remaining goal](gateway-operator-route.md).

## Local source proof

With ansible-playbook available (or ANSIBLE_PLAYBOOK set to its executable),
run python3 -B scripts/openbao/test-operator-ssh.py. Its throwaway OpenBao listens only on loopback,
uses synthetic tokens and generated test keys, temporary HOME, verified TLS, disables
dev token-helper storage, and terminates on exit.
It calls the real setup script and actual OpenBao SSH engine; no provider or production request occurs.
The negative cases reject wrong/extra principals, host certificates, extra extensions, TTL over five
minutes, CA/role administration, another signing role and direct vendor-parent reads. Repeated setup
preserves the same CA. A signed user certificate is decoded by real ssh-keygen. Both machine policy tokens
are tested: Aegis signs only its own role/principal, both cross-role requests fail,
and the real client obtains each machine's certificate through TLS before the
SSH boundary verifies its distinct principal and account target. Haven can run
the same five fixed team modes without assuming Aegis's identity; both clients
and the forced command reject provider/mint/keys/model-login requests. SSH
transport and the privileged subprocess are replaced; this does not claim
installed SSH login or privileged execution. OS-account selector attribution rejects
caller-environment impersonation. Both actual sshd effective configurations and
sudoers are checked, including each independent revoke and ordinary-user defaults.

The forced-command tests exercise its actual parser and main, mocking only the privileged subprocess
boundary. Invalid commands never reach sudo; a manager failure prevents status; no ambient token enters
the subprocess. Actual sshd -T checks user-specific restrictions with a generated fixture host key;
actual visudo validates the dedicated sudoers. The argument matrix matches
the rendered regexes in Python, not through an installed sudo authorization
check. These are not installed SSH authentication or sudo execution tests.
Existing scripts/gateway/test-queue-check remains the queue-policy owner; no copied approval algorithm.
The issuer/account suite takes about seven seconds because it runs real TLS signing,
OpenSSH/visudo and three fresh Ansible refusal/default-off runs. Those effect-ordering
boundaries cannot be established by mocked setup success. The separate client suite
remains subsecond.

The first source run's issuer/negative tests passed, but sshd refused the fixture's absent host key.
That is a test-setup failure, not a product result; the corrected fixture generates its own host key.
Record final check output and independent precommit review separately. No baseline red claim for a new
missing executable: that would prove setup only. A future regression should weaken a real role/parser
restriction and make these negative cases fail at the intended boundary.

## Runtime gates, not run by this source change

1. Existing root-token ceremony configures the new CA/role and narrow signing policy; record its public
   fingerprint and planned-to-live registry dates. Never replace an existing CA as routine repair.
2. Reviewed role activation supplies that verified public CA. Validate effective sshd restrictions in
   the full deployed configuration and independently prove ordinary users/root access is unchanged.
3. Haven integration holds its ephemeral private key locally and signs only its public key. Verify
   strict gateway host trust, exact principal/account, certificate expiry, plain/wrong/expired/host-cert
   denial, no shell/PTY/forwarding, and the narrowly allowed direct network path.
4. Queue/go/source/lock checks precede execution. A successful login/zero exit is not a verified Deploy;
   reconcile role/Wazuh task-specific receipts and any UNKNOWN interrupted result before retrying.
5. The integrated device flow still needs real phone Keycloak reachability plus NFC WebAuthn/YubiKey
   acceptance. Private link delivery, pending/slow-down/denial/expiry/cancellation and token cleanup must
   also have synthetic tests. Terminal PIN ceremonies remain computer-bound; no Environment substitute.

Review and activation are distinct. Independent Claude Code/Codex review must precede the implementation
commit; its verdict does not grant publication, installation, minting, live queue work or customer activation.

## Job-owned device-flow source proof

Run python3 -B scripts/openbao/test-device-approval.py for synthetic pending/slow-down, denial, expiry,
foreign verification origin, memory-only token return, exact read refusal and revocation boundaries.
The existing test-local.sh/test-staff.py loopback suite adds same-job control-group authorization and
staff-token revocation against real OpenBao. Actual private delivery and phone NFC are NOT proved.
Run python3 -B scripts/gateway/test-operator-client.py for real bounded pickup through the private
sender adapter, exact audience/PID/issuer checks, no link in logs/receipt, stale-process/mode/symlink
refusal, strict SSH flags, public-key-only signing and tmpfs key cleanup. HTTP/SSH and native delivery
are replaced only at external boundaries. No actual message was sent; adapter binding and a real
native delivery receipt remain runtime acceptance gates.

## Ordered activation and explicit off-switch (review5795415512)

No live step was performed by this source repair. Each stage uses reviewed main,
gateway locks and worker-owned Deploy. The approved827goal covers normal
delivery; do not replace technical gates with another generic go ask.

1. Land repaired source only after current-head independent/GitHub review and
   checks. A role run installs mint owners, but batch approval remains default;
   it must not break an existing attended batch.
2. Apply reviewed tofu/staff-keycloak through installed platform-tofu to create
   public device-only openbao-mint with the existing passkey flow/pinned ES256
   key. No new secret/client credential is introduced.
3. Existing recovery/YubiKey root-token ceremony runs configure-staff, installing
   jwt-mint restricted policy/role/group and reusing/configuring SSH CA. The new
   account cannot bootstrap itself. Never regenerate trust to fix a403.
4. Retrieve public CA through verified TLS, record independent fingerprint,
   commit inventory enabled=true, revoke=false and verified PUBLIC CA.
5. Installed main-only platform-role-self installs the certificate operator.
   The role checks sshd -t full main config and sshd -T effective restrictions
   before reload. Confirm ordinary operators/root access unchanged; plain/wrong/
   expired/host certs, PTY, shell/forwarding denied. Record actual results;
   source tests are not this proof.
6. Bind Haven gateway hostname/port to existing authoritative host-key record.
   No keyscan/accept-new-as-authority. Bind actual native private delivery. Compare
   the user code on the Keycloak page (the page shows the code, not the job
   or parent path; those are in the private message for the record). Capture the
   synthetic consent screen naming the vendor-parent client after YubiKey
   authentication and before token release; prove Deny releases no token.
   Confirm an attached scope is displayed and repeat sign-in as the same user:
   Keycloak may persist consent or skip undisplayed scopes, so one first-grant
   screenshot is insufficient. Do not infer an every-job consent guarantee.
   A matching agent-displayed code is not origin binding. Record Samuel's
   explicit decision on the false-link residual risk on #781 before enabling;
   never approve a general staff sign-in from a relayed job link.
7. Refresh queue/source/go fingerprint and locks for a real job, retaining exact
   path, one unwrap, revocation and UNKNOWN reconciliation. Phone/NFC/YubiKey
   acceptance and real private receipt remain live proof, not fixture inference.

**Off-switch:** reconcile active jobs, commit inventory enabled=false/revoke=true,
run installed platform-role-self from reviewed main in its Deploy, under its lock. This
replaces the operator drop-in with DenyUsers arc-operator and removes its CA
trust, sudoers, selector and root pickup helper. Full sshd syntax is checked
before reload. Account/CA retained: no data deletion, rotation or rewind;
certificate expiry does not stop a running job. Real operator login must fail
while ordinary operators still work. Re-enable is a reviewed enabled=true/
revoke=false+verified-CA role run, not hand work.

Source proof runs actual sshd/visudo on enable/revoke fixtures; real loopback
OpenBao proves restricted mint JWTs cannot write secrets/read handoff or parent
values/approve unrelated parents, even for a person also in staff-write. General
staff/batch tests remain intact. No live revocation/install/provider change.
