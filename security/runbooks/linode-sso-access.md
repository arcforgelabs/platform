# Linode Cloud Manager sign-in

[Change record #2841](https://github.com/arcforgelabs/platform/issues/2841) tracks the switch. Check the latest receipt before acting. The earlier Keycloak plan and its deployment helper describe the previous issuer.

## Compare the sign-in settings

In Cloud Manager, open Identity & Access → Settings → Manage SSO Enforcement. Match the issuer, login URL, certificate and identity element as a set. Keep Enable SSO and Enforce SSO on. Keep the existing required user and sole emergency exception. The required list is inactive under global enforcement.

| Setting | Cloudflare Access | Previous Staff issuer |
| --- | --- | --- |
| Label | cloudflare-access | staff-keycloak |
| Entity | https://arcforgelabs.cloudflareaccess.com/19e1cd24ce33581094c153b655511156751c390a56676937b93bd2ce9f9d9f73 | See the Staff realm in the [previous helper](../../scripts/staff-keycloak/linode_sso.py) |
| Login | https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/sso/saml/19e1cd24ce33581094c153b655511156751c390a56676937b93bd2ce9f9d9f73 | Staff realm followed by /protocol/saml |
| Signing certificate SHA-256 at switch preparation | A67FF16CDBCC11BAFE1D64CEC8762966E9EEB277F108B22E630CF1B8B4C26763 | D3EF01DDAA2948C9F05D79C554809ED39BAEB54B275761D1FFF2D78284BE2A13 |
| Identity element | Name ID | Name ID |

Workspace sends the primary email to Access. The dedicated Linode Cloud Manager SaaS application limits access to the single approved Staff email and Workspace provider. The app and policy request a security key on each access with immediate policy expiry. In a separate test, a repeat login succeeded 5.50 seconds after the first login with the key unplugged. Access asked for the key at 36.68 seconds. The maximum reuse time is unknown. [#2831](https://github.com/arcforgelabs/platform/issues/2831) tracks accepted rapid repeat behaviour. An existing factor permits changes to registered keys. The three current registrations are not a permanent hardware allowlist.

## Verify and recover

Keep the excluded Google administrator available. Its login may reuse a Google session. If Google sign-in is unavailable, defer operations needing a new session. Use a separate browser session for the routine user. Confirm the key challenge and the expected account and role. Record the results without assertions, credentials or approval links.

The previous issuer needs the Staff VM running. Before stopping the VM, verify emergency access independently and retire this fallback. The private identity migration workspace holds the original public certificate in `outputs/linode-rollback-staff.pem`. Check its fingerprint against the table. No live restore was proved.

If the switch fails and the previous issuer is still available, use the emergency administrator to restore the saved issuer, URL, label, Name ID mapping and single original trusted certificate. Match the complete fingerprint before saving. The Staff metadata published two signing certificates at preparation. Only one was trusted. Avoid the old helper's rollback command because it turns enforcement off. Read back both switches, the exception and the trust set. Check user access separately. The previous Staff sign-in was already failing before the switch.
