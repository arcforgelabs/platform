# Rename the Cloudflare Access team domain

The Zero Trust team domain is `arcforgelabs` (`arcforgelabs.cloudflareaccess.com`).
On 30 Nov 2026 it was renamed from `steep-queen-0096` in the dashboard before
the code moved. All sign-in stopped for about 70 minutes, and Arc and RoboForge
could not deploy the fix. This page records what broke and the order to use.
Do not rename the team again without this page.

## What depends on the team name

| Part | Where it is set | What breaks |
|---|---|---|
| Keycloak OIDC clients for Access | `tofu/keycloak` (`valid_redirect_uris`) | Keycloak refuses the Access callback. |
| Console Worker | `tofu/console` (`ACCESS_TEAM_DOMAIN`) | The Worker checks the token issuer, so every API call returns 401. |
| Tunnels (`origin_request.access.team_name`, `required = true`) | `tofu/customers` per box, `tofu/keycloak-host`, `tofu/chatwoot-host`, `tofu/work-gateway`, `tofu/maintenance-gateway` | The tunnel refuses the new tokens: 502 or a chat that stays on "Connecting". |
| Crabbox coordinator | `tofu/crabbox-coordinator` (`CRABBOX_ACCESS_TEAM_DOMAIN`) | Its Access check fails. |
| WARP host list | `tofu/customers/warp.tf`, shared `tofu/customers` state | Devices do not reach the team domain. Box states do not update this profile. |
| Connect-computer download | `ui/src/lib/downloads.ts` | The WARP enrolment uses the old team. |
| GitHub login method | GitHub OAuth app "OpenClaw Identity for Arc Forge" (not in this repo) | GitHub says "The redirect_uri is not associated with this application". |
| Access MFA security keys | Each user's enrolled keys (not in this repo) | A WebAuthn key works only for the name it was enrolled on: "This security key doesn't look familiar". |
| Browser cookies | Each browser | An old-team `CF_Authorization` cookie gives a 401 loop. `/cdn-cgi/access/logout` fails with "Unable to find your Access organization". |

The box gateways do not depend on the name. Their trusted-proxy auth reads only
the `cf-access-*` headers (`ansible/roles/openclaw-gateway/templates/recommended-setup.json.j2`).

## Order for a planned rename

1. Prepare the operator route in [Gateway access](../gateway-access.md) before the rename.
   Record the reviewed main SHA and each approved target in a [Deploy record](../tracking.md#deploys).
   Keep all existing holds and required human steps. This page grants no deployment authority.
2. Merge a PR that changes every team-domain setting and relevant test (see PR #1965).
3. Rename the team in the Zero Trust dashboard.
4. Apply in this order: `tofu/keycloak-host`, `tofu/keycloak`, `tofu/console`,
   shared `tofu/customers`, each approved `tofu/customers@box-<id>`, then the other live stacks above.
   Shared `tofu/customers` uses the default workspace and updates the WARP profile.
   Each box state updates only that box; it does not update the shared profile.
   Require independent plan review before each apply. Stop for additions, destroys, or unrelated changes.
5. In GitHub, set the Access GitHub OAuth app callback to
   `https://<team>.cloudflareaccess.com/cdn-cgi/access/callback`.
6. Tell every user to do the steps in "Each user" below.
7. Verify that enrolled computers receive the new team domain in their WARP Include profile.
   Verify sign-in through each changed tunnel and service.
   Record each result and the post-apply plan in its Deploy record.

Arc and RoboForge sign in through Access. During a rename they cannot run the
applies. Plan for the break-glass route below, or rename only when an operator
outside Access is ready.

## Each user

1. Clear the cookies for `arcforge.au` and `arcforge.space`
   (Brave: `brave://settings/content/all`, search `arcforge`). A private window also works.
2. An administrator deletes the user's old security keys in Zero Trust,
   **Team & Resources → Users → (user) → MFA Devices**.
3. The user signs in. Access shows "No authentication methods set up". Click
   **Set up MFA** and enrol each security key again. Enrol a backup key too.

Keycloak passkeys (`accounts.arcforge.au`) do not change.

## Break-glass from a Windows workstation

Samuel used this route on 30 Nov 2026 because every agent route depended on Access.
The [incident record](https://github.com/arcforgelabs/platform/issues/1966) records the results.

### Required access safeguards

Follow [Gateway access](../gateway-access.md#the-rule) before sign-in.
Use Samuel's trusted workstation, not an agent host.
Use his dedicated SSH configuration with the verified `IdentityFile` and these settings:

```sshconfig
IdentitiesOnly yes
IdentityAgent none
ControlMaster no
ControlPath none
ForwardAgent no
```

Do not share or forward this connection. Another local process could otherwise reuse privileged access without a fresh PIN and touch.
Check the gateway host key against the retained trusted fingerprint before acceptance.
Sign in as `samuel` on `prod-forge-gateway` through the tailnet, port 2222.
Each new sign-in must require his YubiKey PIN and touch.

Use the reviewed main SHA and approved target from the named Deploy record.
Run only the admitted command:

```sh
sudo -n platform-tofu apply tofu/<stack>[@box-<id>] <full main SHA>
```

The command prints the plan and asks `Type yes:`.
Complete independent plan review before approval.
Press no key before that prompt.
Type `yes` once only for the approved plan.
Typeahead or an empty answer gave "not applied" during the incident.
Record the receipt and verify the post-apply plan before closing the Deploy record.

### Windows observations and key handles

The incident workstation reported `ssh-keygen -K` failures with "invalid format" on the tested Windows OpenSSH 9.5 and 10.4 builds.
This was a resident-key download failure, not proof that authentication with an existing handle fails.
It is not a claim about all Windows installations.
See [Win32-OpenSSH #2427](https://github.com/PowerShell/Win32-OpenSSH/issues/2427) for a related report.

If resident-key download fails, Samuel can transfer his existing matching handle from a trusted Linux workstation.
Use the handle named by his `IdentityFile`, such as `~/.ssh/arc-keychain-yk`, and its `.pub` file.
Check its public fingerprint against the authorized operator key before use.
Use a private authenticated transfer or trusted removable device.
Never put handle files in chat, Git, logs, or an agent host.
Restrict the destination directory and handle to Samuel's account.
On Linux, use directory mode `700` and handle mode `600`.
On Windows, use a private user directory and restrict the handle's ACL to his account.
The handle does not contain the hardware private key; authentication still requires the matching YubiKey, PIN, and touch.

Use one SSH window for the recovery operation.
During the incident, a second window or cancelled prompt appeared to leave a helper that held the key.
An "invalid format" error alone does not prove this cause.
Stop only a confirmed stale `ssh-sk-helper` owned by the user, with no active key operation.
Then reconnect the key and retry the sign-in.
Do not stop another user's helper or an active operation.
