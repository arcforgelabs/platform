# Certificate operator acceptance (#781)

Companion: [implementation and remaining goal](gateway-operator-route.md).

## Local source proof

Run python3 -B scripts/openbao/test-operator-ssh.py. Its throwaway OpenBao listens only on loopback,
uses synthetic tokens and generated test keys, disables dev token-helper storage, and terminates on exit.
It calls the real setup script and actual OpenBao SSH engine; no provider or production request occurs.
The negative cases reject wrong/extra principals, host certificates, extra extensions, TTL over five
minutes, CA/role administration, another signing role and direct vendor-parent reads. Repeated setup
preserves the same CA. A signed user certificate is decoded by real ssh-keygen.

The forced-command tests exercise its actual parser and main, mocking only the privileged subprocess
boundary. Invalid commands never reach sudo; a manager failure prevents status; no ambient token enters
the subprocess. Actual sshd -T checks user-specific restrictions with a generated fixture host key;
actual visudo validates the dedicated sudoers. These are not an installed SSH authentication test.
Existing scripts/gateway/test-queue-check remains the queue-policy owner; no copied approval algorithm.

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
4. Queue/go/source/slot checks precede execution. A successful login/zero exit is not a verified Deploy;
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
