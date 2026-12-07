# Fixed certificate owner — source only, not installed

This cut adds signing and exact certificate withdrawal, not requester enrollment.
The original gateway remains the sole live writer.
No sudo, SSH, menu, Ansible placement or service change comes with this source.
The fixed hardware status login does not admit this root-owned helper.

## Missing authority: explicit bootstrap and placement

The bootstrap owner must supply a reviewed, separately admitted installation on prod-forge-openbao.
That owner must already hold finite nonroot authority to create this delegation.
No such credential or installation route is assumed here.
The helper never creates tokens, installs policies or roles, or calls generate-root.
Unknown root generation stays HELD. Do not use configure-staff.sh as bootstrap.

The bootstrap owner must provide all of the following:

- A dedicated pki-machines role named recovery2059-stack-write, under the existing CA.
- The exact inert fixed-signer.hcl policy, named recovery2059-fixed-signer.
  Its source sits outside configure-staff.sh's policies glob.
- One orphan service token, with only that policy and no default or identity grants.
  It must have renewable=false, period=0, no entity, and native expire_time.
  Its ttl, creation_ttl and explicit_max_ttl must each be positive and at most 3600 seconds.
  Its expiry cannot exceed native issue_time plus explicit_max_ttl.
  The native issue_time must agree with whole-second creation_time within its two-second timestamp bound.
  The admitted native creation path is auth/token/create or auth/token/create-orphan.
  num_uses=0 permits the required metadata reads; this is finite lifetime, not a one-use token.
- Root custody of the fixed files below, including a trusted source/role manifest.

No delegation is activated by merely merging this source.
The token's lifecycle and removal belong to the separate bootstrap owner.
No token value belongs in a command, chat, repository, environment or log.

## Minimal role contract

The owner reads the live role before signing only.
Withdrawal and reconciliation retain credential/policy checks but do not require the signing role.
Removing issuance authority must not prevent certificate cleanup.
It requires the full native role response to match the installation manifest hash.
The bootstrap owner must review every field before pinning that response.
The following fields are mandatory:

- allowed_domains=[recovery2059-stack-write], allow_bare_domains=true.
- allow_subdomains, allow_glob_domains, allow_any_name, allow_localhost and allow_ip_sans=false.
- use_csr_common_name=false and use_csr_sans=false.
- key_type=ec, key_bits=256, key_usage=[DigitalSignature].
- client_flag=true; server_flag, code_signing_flag and email_protection_flag=false.
- Empty allowed_uri_sans, allowed_other_sans, ext_key_usage, ext_key_usage_oids and policy_identifiers.
  Native null is accepted for these empty lists.
- no_store=false, generate_lease=false, not_before_duration=0.
- Integer native ttl and max_ttl: 0 < ttl <= max_ttl <= 300.

The native sign endpoint must support absolute RFC3339 not_after and exclude_cn_from_sans=true.
There is no relative-TTL fallback. A late response must never extend the signed deadline.
This source cut does not prove the installed native API contract or activate that role.
Role defaults outside this list remain subject to independent review and the exact response hash.

## Fixed file contract

All ancestors must be root-owned, with no group/other write and no symlinks.
All files must be regular, root-owned and have one hard link.
Configuration, state, input and credential files must deny all group/other permissions.
The root-owned state directory must have mode 0700.
The installation tree must not be writable by the requester's account.

- /usr/local/lib/openbao-recovery2059 contains the four exact relative paths in the owner's FILES tuple.
  These are the owner, existing public request validator, existing signature owner and fixed-signer.hcl.
- /etc/openbao/recovery2059/installation.json contains only source, files and role_sha256.
  source is the full reviewed source SHA. files maps those four paths to their SHA256 digests.
  role_sha256 hashes the full native role data object, using the owner's canonical() encoding.
  This root-owned manifest is a trusted installer assertion, not remote source attestation.
- /etc/openbao/recovery2059/signer.token holds the finite signer token, with an optional final newline.
  The helper reads it directly into memory and sends it only in the fixed native API header.
- /var/lib/openbao/recovery2059/owner.lock is an already installed private regular lock file.
  No helper replaces or removes it. The kernel releases its process lock after a crash.
- The same private state directory holds request.json, request.csr and request.json.sig.
  Only these public inputs may be placed by a separately admitted owner.
  They must never contain the replacement's private key.

Pinned Python files must have no cached bytecode; the owner refuses caches and disables bytecode writes.
The owner also disables process core dumps before reading a credential.
The host, root OS, clock, reviewed installer and other root processes are the trust boundary.
Root ownership is not protection against a hostile root process.
No caller path, endpoint, source, role, serial or arbitrary command argument exists.

## Fixed operations after separate admission

Run the fixed installed owner with /usr/bin/python3 -I and exactly one verb:
sign, observe, recover-certificate, withdraw or reconcile. This is an interface contract, not an admitted sudo command.
The only native endpoint is existing host-local http://127.0.0.1:8210/v1/.
There are no redirects, proxy settings, new listeners or secret reads.
Each HTTP operation has a three-second socket timeout and a 64 KiB response limit.
The whole operation has a 60-second deadline. Inputs and certificate output have fixed size limits.
Raw API errors, secret response fields and native stderr never reach the caller.

sign reuses the existing canonical request and Samuel's pinned hardware signature verification.
It checks the CSR signature, P256 key, exact CN and CSR digest.
It rejects caller-requested extensions, including SAN and CA requests.
The installed source SHA must match the signed request.
The request still binds prod-forge-gateway-next and its original five-minute deadline.
This signature is not independent approval of a pending secret read or a placement challenge.

The helper checks token metadata, the exact policy text and pinned role before signing.
It syncs sign.pending and its directory BEFORE the single native sign request.
It supplies the public CSR, fixed CN, absolute signed deadline and no caller extensions.
It checks the returned public key, CN, client usage, serial and bounded certificate expiry.
It syncs sign.result before returning the public certificate.
Successful sign returns the public certificate.
recover-certificate returns that same validated, unexpired saved certificate after a lost response.
It is a local read, needs no signer credential, and performs no issuance.
It refuses after withdrawal starts; all other operations return status only.

observe is local and needs no signer credential. It never issues or repairs anything.
A missing sign.result means sign-pending-unknown, even after the signed deadline.
An expired flag reports the public deadline; it does not erase uncertainty or prove token cleanup.
Unknown serials cannot be reconciled or revoked by this cut.
Preserve custody for independent reconciliation or expiry; never create a new reservation to retry.

withdraw revokes only the exact known serial in the checked sign.result certificate.
It syncs withdraw.pending before that one native revoke.
A lost reply remains withdraw-pending-unknown. withdraw never repeats that remote effect.
reconcile reads only that same known certificate's native revocation status.
A confirmed revocation gets a synced withdraw.result. An unconfirmed result stays pending.
It performs no revoke, list, issuance, reset or deletion.
Partial files and sync failures stop progress; preserve them for the installation owner.
No verb resets or archives this one-reservation state directory, even after expiry.

## Native boundary and remaining recovery work

OpenBao's revoke endpoint is mount-wide, not role-scoped.
The ACL therefore permits mount certificate revocation; the private helper limits the chosen serial.
The certificate read ACL likewise covers stored certificates, but supplies no list grant.
Do not expose or share this credential. This cut supplies no token creation or renewal capability.

Certificate revocation DOES NOT revoke issued tokens or wrappers.
This cut creates no auth/cert entry and performs no login, enrollment, secret read or approval.
Full recovery still needs a finite enrollment owner, token/wrapper cleanup and exact independent Samuel approval.
The existing public request lacks a live placement challenge and native human-entity pins.
This signer does not replace those missing controls or authorize any guarded stack-write read.

Proof for this cut is source syntax and diff checks only, as requested.
No new test, suite, fixture, host, live API call, bootstrap, publication or installation ran.
Independent review, required CI, admitted placement and bounded native acceptance remain separate work.
