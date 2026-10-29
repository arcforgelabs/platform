# OpenBao staff sign-in

Code for [arcforgelabs/platform#220](https://github.com/arcforgelabs/platform/issues/220),
[arcforgelabs/platform#215 step 4.2](https://github.com/arcforgelabs/platform/issues/215)
and the [approved design](https://github.com/arcforgelabs/platform/issues/193).
This code does not activate staff access on merge.

**Draft blocker:** the local test found that OpenBao 2.7.1 can unwrap an approved
control-group request more than once. Both body-token and bearer-token requests repeat the release.
The final test assertion fails on this result. Do not activate this code until the OpenBao owner resolves this gate.
`configure-staff.sh` now refuses valid pins too, before any server request.
This also blocks `init.sh` at its public-pin check, before initialization.
There is no override. No OpenBao build is approved for this staff setup yet.
The normal response-wrapping path promises one use; this control-group path did not meet that promise in the local test.
Before the setup hold, the failing run also checked the device helper.

The [OpenBao 2.7.1 request handler](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/request_handling.go#L929-L962)
executes the approved request before it reaches token use and revocation.
Both token routes skip the [normal unwrap cleanup](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/logical_system.go#L3381-L3395).
A helper that revokes the token after release cannot stop direct or concurrent requests.
A shorter expiry does not enforce one use.

Remove the setup hold only with a reviewed, pinned upstream build that passes
the existing replay assertion on both routes. Do not replace that assertion with
an expected replay, a skip, or a helper-only test.

## Groups and access

| Keycloak group and OpenBao policy | Access |
|---|---|
| `staff-write` | Replace keys under `secret/data/*`; no read. Writes under `kv-admin/data/*` need approval. The canary stays denied. |
| `staff-approve` | Review and approve a control-group request; no access to secret values. |
| `admin-read` (no staff group) | Read a parent under `kv-admin/data/*` after one approval. Reserve this policy for a short mint-job role. |
| `platform-gateway` (certificate) | Existing gateway access. All `kv-admin/*` access stays denied. |

`tofu/staff-keycloak/openbao-groups.tf` owns the two staff groups.
`openbao_groups` owns their complete membership lists. Samuel starts in both groups.
The `groups` claim uses short names. OpenBao maps only the two known aliases
on `jwt-staff` to policies. Unknown group names grant no policy.
The staff role grants no read access to the Cloudflare master.
Staff cannot change policies, auth methods, audit devices or mounts.
Those changes still need the YubiKey-held recovery path.

## Public pins and activation

Get Samuel's typed go and a Deploy record before each live change below.
Run privileged commands only on `prod-forge-gateway`, from reviewed code on `main`.

1. Apply the staff groups through the staff Keycloak procedure.
2. Export **only** the public `openbao_jwt` output after the realm apply.
   In an approved root session, use
   `platform-tofu tofu tofu/staff-keycloak output -json openbao_jwt`.
   Do not export the complete state or all outputs.
3. Replace `scripts/openbao/staff-jwt.json` with that output in a reviewed pull request.
   Check the issuer, audience, client and each key fingerprint through the staff Keycloak owner.
   Keep all trusted keys during a rotation.
4. Run `scripts/openbao/configure-staff.sh --check` locally. It checks public data only.
   Empty pins stop this check. Valid pins still hit the replay hold until a safe build passes the gate.
5. Install the gateway-runner role from the merged commit to add the fixed `staff` step.
6. For a new OpenBao, the existing `platform-openbao init <commit>` step calls this configuration.
   For an existing OpenBao, use `sudo platform-openbao staff <commit>` during an approved recovery session.
   It writes policies, the `kv-admin` mount, JSON Web Token auth, the staff role and group aliases.
   It accepts no new secret or root token in a command argument.

The `staff` step needs a short root token through the existing protected token helper.
The wrapper does not accept a token from an operator or open a root shell.
The recovery owner must arrange and clear that helper during the approved session.
Revoke the root token after setup. Never run `init.sh` on an existing OpenBao.
`OPENBAO_STAFF_JWT_FILE` selects public pins for direct checks and local tests.
The fixed gateway step always uses the reviewed file in its fetched commit.

## Staff sign-in

Run this on your workstation, with `bao` on the command path:

```bash
export BAO_ADDR=https://prod-forge-openbao.tail652898.ts.net:8200
unset BAO_TOKEN VAULT_TOKEN
scripts/openbao/staff-login.py
```

Open the link on the tailnet. Check the code. Use your YubiKey with its personal identification number (PIN) and touch.
The helper uses the public `openbao-cli` client and sends the signed token to
`auth/jwt-staff/login` through standard input. It stores the returned OpenBao
token with `bao login -no-print -`. No access token goes to the terminal or command arguments.
The token lasts at most five minutes. `STAFF_KEYCLOAK_CA` can select a trusted certificate file.
OpenBao validates ES256 signatures against the public pins. It uses no discovery or remote key URL.

## One approval per batch

The approver belongs to `staff-approve`. Start a fresh staff sign-in for each batch.
Review the request path and requester before approval:

```bash
bao write sys/control-group/request accessor=<request-accessor>
bao write sys/control-group/authorize accessor=<request-accessor>
```

The accessor is an identifier, not the wrapping token. Never paste the wrapping token into a command argument.
The mint job must keep its wrapping token in memory. The intended flow unwraps once after approval.
It uses the parent for one batch, then discards it. The draft blocker above prevents activation of this flow.
Requests expire after five minutes. Self-approval is off, even when a writer also belongs to `staff-approve`.
A human write therefore needs a different approver. A job request can use Samuel's approval.
OpenBao checks group membership; it cannot require a new physical touch on the authorization endpoint.
The fresh device sign-in supplies the YubiKey tap for the batch. Do not reuse an approver session across batches.

The mint-job role and the Cloudflare master move belong to arcforgelabs/platform#215 step 4.3.
This change creates neither that role nor a stored parent key.
Give each future job only its exact parent path, with the same control-group factor.
Do not attach `admin-read` to staff or the gateway certificate.

## Rotate the ES256 key

1. Add a new enabled ES256 key in staff Keycloak with `active = false` and higher priority.
2. Apply that reviewed change after Samuel's go. The old key still signs tokens.
3. Export `openbao_jwt` again. Add the new public key to the pins; retain the old key.
4. Review and merge the pins. Run the approved `platform-openbao staff <commit>` step.
5. Check that OpenBao holds both keys before you activate the new signing key.
6. Set the new key active in a separate reviewed change. Apply after Samuel's go.
7. Prove staff sign-in with the new key and a YubiKey.
8. Wait for old access tokens to expire, including OpenBao's clock allowance.
9. Remove the old key through reviewed changes and approved configuration steps in both systems.

If sign-in fails, return signing to the old key while both pins remain.
Do not activate a key before OpenBao trusts it.

## Local proof and live gates

Use the OpenBao version in `versions.yaml` (2.7.1):

```bash
scripts/openbao/test-local.sh
```

`python3 -I scripts/openbao/test-staff-gate.py` checks that valid pins cannot
start setup or pass the pre-init check. It needs no OpenBao binary.
Its passing result proves the setup hold only.

While the setup hold remains, `test-local.sh` exits 1 before staff configuration.
This is a blocked result, not a passing replay gate. The unchanged replay
assertion remains in `test-staff.py`. The full run at commit `5ffb0b1`
reproduces both replay failures with the pinned binary.

After the hold is resolved, the test starts one loopback server with synthetic keys and secrets.
It checks gateway denials, signed staff tokens, group access, approval, the one-use security gate,
repeated configuration and the actual device helper against a local Keycloak stand-in.
It never connects to the live realm. The server test takes more than five seconds because Raft must initialize.

After merge, Samuel must approve the live gates separately:

- Staff sign-in and group checks with YubiKey taps.
- A job request that waits, then releases once after a fresh approval sign-in. Resolve the local replay failure first.
- A denied gateway-certificate read of `kv-admin/cloudflare/master`.
- Stop staff Keycloak, then prove OpenBao unseal and gateway certificate access. Restart Keycloak after the check.
- Check real audit lines for `auth/jwt-staff/config`, device sign-in and `sys/control-group/authorize` with the Wazuh owner.

The local test cannot prove passkey enforcement, live audit field shapes or the outage gate.
See [OpenBao control groups](https://openbao.org/docs/concepts/control-groups/) for the request flow.
