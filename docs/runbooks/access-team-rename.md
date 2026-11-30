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
| WARP host list | `tofu/customers/warp.tf` | Devices do not reach the team domain. |
| Connect-computer download | `ui/src/lib/downloads.ts` | The WARP enrolment uses the old team. |
| GitHub login method | GitHub OAuth app "OpenClaw Identity for Arc Forge" (not in this repo) | GitHub says "The redirect_uri is not associated with this application". |
| Access MFA security keys | Each user's enrolled keys (not in this repo) | A WebAuthn key works only for the name it was enrolled on: "This security key doesn't look familiar". |
| Browser cookies | Each browser | An old-team `CF_Authorization` cookie gives a 401 loop. `/cdn-cgi/access/logout` fails with "Unable to find your Access organization". |

The box gateways do not depend on the name. Their trusted-proxy auth reads only
the `cf-access-*` headers (`ansible/roles/openclaw-gateway/templates/recommended-setup.json.j2`).

## Order for a planned rename

1. Merge a PR that changes every `team_name` default and test (see PR #1965).
2. Rename the team in the Zero Trust dashboard.
3. Apply in this order, each change-only (0 add, 0 destroy): `tofu/keycloak-host`,
   `tofu/keycloak`, `tofu/console`, then each `tofu/customers@box-<id>`, then the
   other stacks above that are live.
4. In GitHub, add the new callback to the Access GitHub OAuth app:
   `https://<team>.cloudflareaccess.com/cdn-cgi/access/callback`.
5. Tell every user to do the steps in "Each user" below.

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

Used on 30 Nov 2026 because every agent route depended on Access.

- Sign in as `samuel` on `prod-forge-gateway` (tailnet, port 2222) and run
  `sudo -n platform-tofu apply tofu/<stack>[@box-<id>] <full main SHA>`. It prints the plan
  and asks `Type yes:`. Press no key before that line, then type `yes` once.
  Typeahead or an empty answer gives "not applied".
- Windows OpenSSH (9.5, 10.4) cannot list resident FIDO keys: `ssh-keygen -K` fails
  with "invalid format". Copy the key handle (`id_*_sk` and `.pub`) from a Linux
  machine where it was saved. The handle is useless without the YubiKey, PIN and touch.
- Open one ssh window at a time. A second window, or a cancelled prompt, leaves an
  `ssh-sk-helper` that holds the key. The next sign-in then fails at once with
  "invalid format". Stop the helper and plug the key in again.
- Check the gateway host key against the last recorded fingerprint before you accept it.
