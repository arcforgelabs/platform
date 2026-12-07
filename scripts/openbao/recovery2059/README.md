# Bounded OpenBao recovery source — #2059

## Result: non-activating source subset

- This source supplies public request checks, local custody and an inert requester policy.
- Native OpenBao 2.7.1 tests qualify signing, token limits and external-group approval primitives.
- The fixed host enrollment, approval, reconciliation and withdrawal owner is **not implemented**.
- No installer, live pins, host receipt or independent OS login route is supplied.
- No source success authorizes installation, enrollment, private intake or placement.
- Existing YubiKey gates, source review, required CI and exact-source physical approval stay in force.
- Existing machine roles, policies, CAs, listeners, network rules and the old gateway stay unchanged.

A CSR is a public certificate request signed by its machine key.
SSHSIG is an OpenSSH signature over exact public bytes.
An entity is OpenBao's record for one identity across its sign-in methods.
An accessor identifies a token without revealing its secret value.
A control group holds a read until a separate identity approves it.
SPKI is the certificate's public-key data.

## Scope and public preparation

Samuel's access-purpose decision covers only a fixed OpenBao host recovery route.
Its scope is temporary replacement requester enrollment, CSR signing, reconciliation,
withdrawal and Samuel's independent approval of one guarded stack-write read.
It does not cover a shell, copied private keys, provider writes, R2, spend or service transfer.
It does not create a service, controller, listener or installer route.
The gateway App and sign-in service are not recovery dependencies to add here.

The public CSR must use P256 and the fixed common name recovery2059-stack-write.
The replacement keeps its private key. Only its public CSR may reach the signer.
The existing pki-machines CA keeps its private key inside OpenBao.
A future fixed signer must use sign, never issue, and discard CSR extensions.

recovery-request2059.py supports only:

- inspect-public SOURCE REQUEST_JSON CSR: inspect the exact public request and CSR signature.
- reserve-public SOURCE REQUEST_JSON CSR SSHSIG DIRECTORY: verify Samuel's existing public inventory pins and reserve local custody.
- observe-public DIRECTORY: observe that same reservation without another effect.

Run the reviewed archive's copy with python3 -I. These operations use public files only.
They do not read stdin. All live verbs are absent and fail before input.
Success says public-preparation-only. SOURCE is an assertion, not an install receipt.

The JSON uses exact canonical ASCII bytes with one final newline. Its fields are:
version=1, action=enroll-temporary-requester, issuer_host=prod-forge-openbao,
target=prod-forge-gateway-next, role=recovery2059-stack-write,
path=kv-admin/data/platform/stack-write, source (full reviewed SHA), deploy,
csr_sha256 (exact CSR bytes), nonce (64 lowercase hex characters), issued_at and expires_at.
The time fields use integer Unix seconds and allow at most 300 seconds.
The signed namespace is arcforge-openbao-recovery2059.
The existing verifier checks the enrolled public key and signed PIN/touch flags.
Stock OpenSSH checks the signature. No software key or fallback is admitted.
No fixture proves successful physical approval.

DIRECTORY must already be private. One fixed reservation name prevents silent replacement.
The owner syncs the record and directory before success. Partial writes and sync errors block reuse.
Observation never deletes or resets custody. It can inspect an expired reservation.
Each operation opens and checks the private directory again. It opens the saved
record once without following a link, checks that same file and limits its read.
A pipe, changed directory permissions or changed record encoding stops the check.
This protects local preparation; it does not exclude another process of the same user.
This is local preparation custody, **not** a trusted host issuance ledger.
The public request does not yet bind a live placement challenge, pending accessor or verified native human pins.
Do not issue or approve from this preparation record.

requester.hcl stays outside configure-staff.sh's policy glob. No role references it.
It grants one exact read path with the existing staff-approve group and five-minute request limit.
It grants no default, list, write, neighboring, mint, renewal or approval capability.
A one-path policy is not a one-request counter. Do not run configure-staff.sh for recovery.

## Proposed source contract: capability and hard expiry

This is a proposed repository contract change, **not installed or live policy**.
Independent exact-code review must examine it before publication.
The earlier literal non-renewable wording was a custom source requirement.
It is not a native certificate-auth service-token property in OpenBao 2.7.1.
Do not change any installed gate from this proposal.

The proposed requester uses individually revocable service tokens with:

- Truthful native renewable=true metadata.
- ttl=max_ttl=explicit_max_ttl=300 seconds and period=0.
- No default, entity or group grants, beyond the exact requester token policy.
- No renewal, token mint, credential issue, identity mutation or approval grants.
- A separate machine entity with one reserved CN and exact-leaf certificate binding.

The requester cannot renew. A privileged renewal cannot move expiry past the original issue-time hard limit.
The native renewable=true flag remains a tradeoff: a privileged caller can attempt renewal.
Future privileged policy or identity drift matters. Recheck isolation before approval and cleanup.
Do not call this an intrinsic non-renewable lease or hide the flag.
Do not substitute a batch token: it cannot be individually revoked.

Upstream source supports these distinct facts:

- [Service-token metadata](https://github.com/openbao/openbao/blob/v2.7.1/sdk/helper/tokenutil/tokenutil.go#L287-L297) marks certificate service tokens renewable.
- [Native renewal](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/expiration.go#L1409-L1440) uses the token's original issue time.
- [TTL calculation](https://github.com/openbao/openbao/blob/v2.7.1/sdk/framework/lease.go#L37-L108) caps expiry at that start time plus explicit max TTL.
- [Renewal endpoints](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/token_store.go#L544-L632) use normal API authorization.
- [Batch revocation](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/token_store.go#L3218-L3230) is refused.
- [Certificate login](https://github.com/openbao/openbao/blob/v2.7.1/internal/builtin/credential/cert/path_login.go#L112-L199) uses the leaf CN as its entity alias.
- [Exact-leaf matching](https://github.com/openbao/openbao/blob/v2.7.1/internal/builtin/credential/cert/path_login.go#L313-L337) compares certificate bytes.
- [Derived grants](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/request_handling.go#L135-L192) include current entity and group policies.
- [Human approval](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/control_group.go#L399-L427) uses current direct and inherited groups.
- [Self-approval](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/control_group.go#L279-L290) compares entity IDs.

## Native proof and concrete gaps

The one disposable TLS fixture tests the real API with fake data and no inherited credentials.
It proves native CSR signing without a private-key response, matching SPKI,
fixed CN, client-only usage, discarded CSR SAN/CA/server extensions, serial and certificate expiry.
It proves exact-leaf login, same-CN wrong-key refusal, empty machine grants,
renewal/mint denials and the privileged renewal hard cap.
The renewal check allows less than 1.1 seconds for native timestamp precision.
Elapsed token, certificate and wrapper tests use short analogues, not a full 300-second wait.

The fixture now uses native ES256 JWT login, an external staff-approve group,
its group alias and the current mount accessor. It verifies repeat human login uses the same entity.
It proves pending path/operation/entity inspection, self-approval refusal,
lost approval response observation, duplicate approval refusal and explicit wrapper revocation.
It also proves an added token alias keeps the human's existing inherited policies.
It does not pin any real human, read secret metadata or prove independence from live sign-in.

These gaps are test results, not waived requirements:

1. Certificate login can mint repeated tokens, including omitted-name login and lost responses.
2. Certificate expiry and role removal stop login, but do not revoke issued tokens.
3. One exact read path permits multiple pending control-group requests.
4. Any current staff-approve member can approve; the group rule does not pin Samuel.
5. An approved control-group wrapper can repeat the deferred read before explicit revocation.

The fifth result differs from ordinary single-use response wrapping.
The native [guarded unwrap dispatch](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/request_handling.go#L925-L961)
returns through the deferred original request. The fixture observes two successful reads from one approved wrapper.
It then revokes that wrapper accessor and proves reuse fails.
Do not infer one-use behavior from the wrapping token's num_uses metadata.
A client-side “unwrap then revoke” sequence alone cannot exclude parallel or lost-response reads.
The fixture also qualifies a smaller native candidate: token_num_uses=2.
The guarded request consumes one use. Its deferred read consumes the second use.
Exactly one of two racing unwraps returns the fake marker; later unwrap and direct read fail.
A count of 1 breaks the deferred read, so do not select it blindly.
This is per-token candidate proof, not a selected live setting or one-enrollment guarantee.
Fresh certificate login still produces fresh tokens. Cutoff, one selected pending request,
all other token revocations and exact Samuel approval still need the fixed host owner.
Retain and revoke every wrapper accessor even when its original requester token is gone.

After cutoff, the fixture scans native token accessors, recovers an unreturned login accessor,
revokes matching machine tokens and verifies an old role still works.
This proves native primitives, **not** durable exhaustive reconciliation.
It does not test a finished owner's crash handling, concurrent cutoff race,
API faults, changed list schema, pagination, unknown wrappers or partial revocations.
Unknown wrapper provenance must not cause broad revocation of other users' wrappers.

## Next source boundary — still blocked

The full root and issuer lifecycle exceeds this bounded source subset.
Do not add callable live scaffolding while cleanup or one-read semantics remain unresolved.

1. The source owner must finish the existing root-generation/cleanup boundary first.
   Reuse or safely refactor staff-setup.sh; do not copy its broad configure-staff operation.
   Use only existing host-local loopback 8210 and privately decrypted material in pipes.
   Never return root, place secrets in arguments/logs/files, or use an environment-supplied root as a live shortcut.
   Generation start/update lost replies must preserve the same request and any unknown root outcome.
   Cancel only a proven owned generation. Verify temporary-root revocation natively, including a lost revoke reply.
   Current staff-setup.sh is not a complete crash-recovery owner for this new host route.
2. The source owner must bind one fixed trusted host reservation before signing.
   Bind exact source, Deploy, target, CSR digest, nonce, expiry and live signed placement challenge.
   Bind its later approval to one exact pending accessor and Samuel's verified existing native entity.
   A caller-chosen source path or successful preflight cannot attest installation or root custody.
3. The source owner must enforce a finite total enrollment window and preserve isolation.
   Constrain certificate NotAfter to the signed enrollment deadline, not just a relative role TTL.
   Account for tokens issued at the last valid instant: each can survive up to 300 more seconds.
   Do not describe the per-token cap as one total 300-second session.
   Refuse alias reuse/merges, extra aliases, direct policies, memberships and unexpected native grants.
   Check all existing matching role/mount alternatives, including omitted-name login.
4. The source owner must cut off fresh login before exhaustive token and wrapper reconciliation.
   Account for in-flight login at cutoff and all accessors, including lost issuance/read replies.
   Native 2.7.1 returns a full keys list; reject errors, partial/unknown schemas or unexpected pagination.
   Persist partial outcomes and require same-request observation; never reset or blindly reissue.
   Revoke matching authority only. Verify zero remaining authority and retain unresolved provenance.
5. The source owner must prove one-read enforcement and exact independent approval.
   Keep all privileged HTTP paths fixed; never expose a generic API or staff-derived token to the client.
   A native human alias/token role must account for ALL inherited policies; an alias strips none.
   Match pinned expected inheritance or refuse. Root custody is not general human impersonation authority.
   Refuse empty/mismatched pins, wrong path/accessor/entity, expired approval and duplicate/replacement requests.
   Preserve consumed/unknown state after a lost approval, unwrap, revoke or sync reply.
6. The security owner must independently obtain Samuel's existing entity, external group and mount-accessor public pins.
   No IDs are invented here. Native configuration must refuse while these pins remain unset.
7. The bootstrap owner must name an admitted independent OS installation route.
   The provider console currently reaches Linux login only. That is not an admitted install channel.
   Do not create SSH/root/password/rescue grants, generic install commands or bypass instructions.
   A future candidate must refuse live action without a trusted root-owned source/install pin and custody.
8. Independent exact-code review and required CI must pass before any physical approval or installation.
   Native live acceptance must then prove independence, bound approval, cleanup and unchanged old roles before private placement.

No step opens 8210, changes listeners, restarts OpenBao, changes Raft/seal state or reads a real recovery kit.
No live route, host pin, installer or source deployment is qualified by fake-data success.

## Focused proof

Run from the repository root with already installed tools:

- python3 -I scripts/openbao/test-recovery-request2059.py
- python3 -I scripts/openbao/test-recovery2059-policy.py
- python3 -I scripts/gateway/test-replacement-build-owner.py Signature
- git diff --check

Public tests use real OpenSSL and reject damaged CSR signatures even if OpenSSL exits zero.
Native tests start one disposable TLS loopback OpenBao 2.7.1 server and stop it in finally.
The native suite is positive primitive proof plus explicit gap reproductions, not an activation test.
Required CI and independent review remain pending. No commit, publication, live operation or hardware prompt occurred.
