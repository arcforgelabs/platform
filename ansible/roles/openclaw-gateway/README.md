# openclaw-gateway

### Model Notes

New customer gateways on OpenClaw 2026.12.17 or later receive the local Model Notes extension and the [shared skill](https://github.com/arcforgelabs/agent-skills/blob/79ea586d83d5a68da9f6d0a91955ab89047247f6/skills/model-notes/SKILL.md) on first setup. Existing gateways, imports, restores and explicit plugin choices are preserved. The role extracts the compatible hooks from the verified Model Notes ClawPack into `/opt/arcforge-model-notes`. The standalone ClawHub package requires 2026.12.20 or later.

Profiles start empty. The prompt hook has conversation read and prompt modification permission. It ignores message contents and selects guidance by agent, provider and model ID for qualifying local Ollama models. The gateway operator can run `node /opt/arcforge-model-notes/picker.mjs <agent-id>` to manage notes. No model, provider or elevated agent tool is added.

### New customer isolation

Fresh customer installs use isolation by default. The first run checks for an existing service account or home before creating either. Set `openclaw_gateway_isolation_rollout: false` before provisioning to opt out. A root-owned marker retains this choice on later runs. Previously provisioned installations stay on their original profile. The legacy desktop, Docker group and administrator exceptions described below do not apply to the new profile. Do not enroll an existing host by manually creating the marker.

The new profile uses a per-user rootless engine, private sandbox workspaces, a sandbox browser and a separate TigerVNC container connected to OpenClaw Systems through loopback. The desktop does not run as the Gateway user. The isolated setup assumes Ubuntu's openclaw account with a single subordinate ID range. UID 1000 in the container maps to the range start plus 999. Only newly created sandbox directories inherit the access rules. See the [isolated agent lab](../../../scripts/agent-lab/isolation.md) for local testing and deployment limits.


New isolated desktop homes use the existing XFCE theme and wallpaper. The three dock shortcuts use the Globe, Folder and Terminal artwork from the [Console preview](../../../ui/src/features/gateways/desktop-access.tsx), exported from lucide-react 1.61.0 with the [upstream license](files/desktop/icons/LICENSE). Google Chrome Stable (amd64), Thunar and XFCE Terminal keep their packaged commands. Reapplying the role checks Google's stable release metadata and rebuilds the signed package layer when it changes. The image supplies the SVGs separately from app packages. Home volumes retain their layouts. Only an exact match for the original Platform Firefox shortcut is upgraded in place. Firefox profiles are left on disk and are not imported.

Chrome needs nested namespaces for its own sandbox. The isolated desktop uses a pinned [Moby profile](https://github.com/moby/profiles/blob/8c7b0d245fcc96dcb12ded02e1c2a976933cda90/seccomp/default.json) plus specific clone and unshare flags and chroot. These syscall exceptions apply to every process in this desktop, including its terminal. The shell sandbox and browser sidecar retain their own policies. Keep the profile and Google signing key pins current and check Chrome startup on the target kernel when refreshing them. The desktop remains non-root with all capabilities dropped and no new privileges.

The inside of one customer OpenClaw Gateway host: stock
OpenClaw from upstream, set to the recommended setup, behind Cloudflare Access.
It copies the hand-built reference, prod-golden (18 October 2026, New
Customer Gateway page, phases 2 to 6). `tofu/customers` builds the host
first.

Run it on prod-forge-gateway from a copy of a merged commit. It reaches each
host's sshd through the host's own Cloudflare tunnel as `arcforge`
(`<client id>-ssh.arcforge.space`, `cloudflared access ssh` with the build
service token that `platform-customer-gateway` puts in the run's environment).
Customer hosts are not on the tailnet:

```bash
cd ansible
ansible-playbook playbooks/openclaw-gateway.yml --check --diff
ansible-playbook playbooks/openclaw-gateway.yml --diff
```

| Tasks | What |
|---|---|
| `base.yml` | `arcforge` admin (key only, passwordless sudo), `openclaw` service user (docker group, linger; its systemd manager gets upstream's 330 s stop timeout and io delegation for agent-exec isolation, each drop-in written once), Docker from Ubuntu, 2 GB swap, unattended upgrades, sshd on 2222 only with root login off (`ssh.socket` drop-in, daemon-reload and socket restart) |
| `openclaw.yml` | Node 24 from NodeSource and the GitHub CLI (`gh`) from GitHub's apt repo as root (each key checked by fingerprint; `gh` is installed only, never signed in, so each user connects their own GitHub account in OpenClaw), then as `openclaw`: `install.sh --no-onboard --version <openclaw_gateway_version> --verify` (2026.11.10; a first team-storage install refuses anything older than 2026.11.6), `openclaw onboard --non-interactive --accept-risk --auth-choice skip --install-daemon --agent-name <agent>` |
| `audit-repair.yml` | Reads `security audit --json` first, then repairs two drifts the gate counts: an official `@openclaw/*` plugin that OpenClaw installed with a floating spec is reinstalled pinned at the box's own version (`--no-enable` keeps its enablement), and `config unset` removes `agents.entries.<id>.sandbox.docker` from an agent whose sandbox is off (those settings do nothing). Check runs only report |
| Linux Desktop Browser | `plugins.yml` maintains the reviewed ClawHub package on compatible Gateways. Recommended setup enables it and allows `local_browser` in the default policy. The tool requires a turn from the signed-in desktop with a selected WebKit tab. |
| `hubspot.yml` | Only for a box whose customer file says `hubspot: true` (Samuel, 23 November 2026). Use the stock installer for the pinned ClawHub package when absent or older. Keep newer installs and verify the publisher, source and version after installation. The recommended setup turns the plugin on with the store SecretRef `HUBSPOT_TOKEN`; until the admin adds the token, the Gateway starts with the plugin degraded. `checks.yml` accepts the two legacy-extension audit findings only while every extension is a reviewed package (Lossless, and HubSpot on a HubSpot box) |
| `bitwarden.yml` | Only for a box whose customer file says `bitwarden: true` (Samuel, 27 November 2026: the team server first). Local build and archive install for `extensions/bitwarden` (no ClawHub release yet), plus the pinned Bitwarden CLI (`@bitwarden/cli`, `openclaw_gateway_bitwarden_cli_version`) in its own npm prefix under `~/.arcforge/bitwarden-cli`. The recommended setup turns the plugin on in member mode with the OpenClaw Approve card, and the store SecretRefs `BW_CLIENTID`, `BW_CLIENTSECRET` and `BW_PASSWORD` that the box admin types. `checks.yml` accepts the plugin as a reviewed extension on such a box |
| `chrome.yml` | Google Chrome from Google's apt repo (key checked by fingerprint, `/etc/default/google-chrome` stops the package adding a second source), x86_64 only, for the desktop browser on every box and for meeting capture. OpenClaw finds it by itself. A box whose customer file says `meeting_capture: true` (Samuel, 23 November 2026: video meetings, captions only) also gets the stock `@openclaw/zoom-meetings`, `teams-meetings` and `google-meet` packages from `plugins.yml` at the box's own OpenClaw version when absent, and the recommended setup sets `browser.executablePath` and each plugin's `defaultMode: transcribe` (headless only on a box without the desktop). The agent joins a link as a browser guest and reads the platform's captions. No audio bridge, no speech-to-text provider, no auto-start (upstream auto-start is Discord voice only) |
| `google-ipv4.yml` | Every box unless its customer file says `google_ipv4: false` (26 November 2026): the box reaches Google over IPv4 only. Google refused a work (Workspace) account sign-in from the box's hosting IPv6 address after the password and MFA passed ("Service unavailable"); the same sign-in over the box's IPv4 address worked. `files/google-ipv4.nft` (Google's published IPv6 ranges, `goog.json`) is loaded at boot by `arcforge-google-ipv4.service` and refuses IPv6 to those ranges at once (TCP reset, ICMPv6 for QUIC), so Chrome and every other client fall back to IPv4 with no wait and no browser flag. `false` stops the unit, which deletes the table |
| `desktop.yml` | Every box unless its customer file says `desktop: false` (Samuel, 26 November 2026): TigerVNC and XFCE (upstream's package list, no recommends), and one desktop that runs from boot as the service user: `arcforge-desktop.service` (Xtigervnc `:1`, `127.0.0.1:5900` only, no TCP X, VNC password) and `arcforge-desktop-session.service` (XFCE). A first layout from `files/desktop/` (written only when absent, so a person's own layout stays): a 1600x900 (16:9) screen, one see-through dark dock centred at the bottom with soft top corners (Chrome, Files, Terminal), one of four free Unsplash photos as the background (`files/desktop/wallpapers/SOURCES.md`; forest first, a customer file line `wallpaper: <name>` chooses another), no desktop icons, shadows or animations, and no first-run question. The VNC password is made once on the box in `~/.arcforge/desktop/` (mode 600, outside the state folder, never logged or sent anywhere). The recommended setup seeds `desktop.host` in attach mode (port and `passwordFile`), `env.vars.DISPLAY` and `browser.headless: false`, so the Control UI Desktop panel shows the same screen the agent's browser opens on. All three are first defaults, not enforced: a box that set them keeps its own. Nothing new listens on the network; the panel streams through the Gateway behind the tunnel |
| `brew.yml` | Homebrew for skill installers (bundled skills such as summarize offer only a brew install): the build packages, then the official Homebrew installer, pinned to a commit and sha256 (`openclaw_gateway_brew_installer_*`), as `openclaw` with no sudo, at the upstream prefix `/home/linuxbrew/.linuxbrew` that `openclaw` owns. OpenClaw finds brew there itself. Analytics off. First time only; short jobs never run it |
| `secrets.yml` | `~/.arcforge/secrets.json`, mode 600, outside the state folder so no backup or Export takes it (a file at the old `~/.openclaw/secrets.json` moves there once): the Gateway password (made once on the host), the R2 key pair (from the gateway's store) and the backup passphrase from OpenBao custody (every profile, below). Values go in on stdin with `no_log`, never in argv |
| `config-repair.yml` | Before the first CLI call that reads the config: a config the installed OpenClaw rejects only for the old `skills.workshop` key (a newer release moved it to the skill-workshop plugin) loses that key and gets the same mode through `config set plugins.entries.skill-workshop.config.autonomous.mode`. Any other rejection is left for the run to report. A repair also starts the Gateway in `recommended-setup.yml` |
| `recommended-setup.yml` | The recommended settings (`templates/recommended-setup.json.j2`) merged into the config by the box settings rule (see Box settings below): only the enforced list is set on every run, every other setting only when the box does not have it. The installed OpenClaw validates the merged candidate first (a check run too); a config it rejects stops the run before the Gateway stops. The Workshop policy is written as `plugins.entries.skill-workshop.config` (2026.11.10 rejects `skills.workshop`); a legacy key a saved config holds moves there when the release rejects it, and a release with no skill-workshop plugin (2026.11.5, 2026.11.7: it warns "plugin removed") gets the same policy at `skills.workshop`. A first setup (onboarded in this run, or our trusted-proxy setup never written) also gets `browser.extensionRelay.allowLegacyAuth: false`; an existing box keeps its own setting. Then one write with the Gateway stopped, `config validate` and mode 600. Every chat runs its shell in its own Docker sandbox with the agent folder writable and filtered web downloads on new standard installs; the Gateway-side tools that sandboxed chats may call are in `tools.sandbox.tools.alsoAllow`. Memory is Knowledge plus Lossless on every box (see Memory below) |
| `backups.yml` | `storage init offsite`, `storage test offsite`, only during the existing one-time backup or restore check. No schedule is installed. |
| `cloudflared.yml` | `/etc/cloudflared/token` (root only), `cloudflared.service` with `tunnel run --token-file` |
| `no-tailnet.yml` | Customer profile only: if Tailscale is on the host, `tailscale logout`, then purge the package, its source and its key. The run comes through the tunnel, so this does not cut it off |
| `support-ssh.yml` | Customer profile with an SSH route. OpenSSH trusts the box's Access CA from applied state. Pilot boxes require the signed full Arc Forge identity, live staff SSH roster membership and the local UTC grant expiry. Other boxes keep their existing principal rule, including the named Haven exception. See the [pilot and operator checks](../../../tofu/customers/README.md#pilot-for-group-based-support-ssh). |
| `box-roles.yml` | Customer profile with `login: arcforge`: writes `/etc/openclaw-box-roles.json` from the console's box lists and runs `openclaw-box-roles.timer` every minute. Each signed-in person gets the durable role `administrator` (administer group or support address) or `member` (operate group); a profile on neither list gets `observer`. `identityScopes` alone cannot make an administrator, because connection scopes are cut to the durable role |
| `update.yml` | Only in `platform-customer-gateway update` (tags `update`, `never`; the console's "Update OpenClaw" through the box job runner): stock `openclaw update --yes` as the service user, on the box's own update channel, before the config and checks tags. A full set-up never runs it |
| `metadata-guard.yml` | Customer profile only, before OpenClaw is installed: only root may reach the Linode metadata service, which holds the first-boot user data with the tunnel token. Rules and unit come from `tofu/modules/gateway-host` (one source with cloud-init); the run checks that the table is loaded |
| `checks.yml` | `gateway status --deep --require-rpc`; the unit's boot-start policy and the stock `Proactive check (<agent>)` (a first setup must be enabled and have the check enabled; an existing box gets a note and the run carries on); `security audit --json` with no critical finding; more than three warnings are noted with each finding's detail and do not stop the run (Samuel, 25 Nov 2026: drift is observed, not forced; the two Lossless findings are accepted only while Lossless is the one extension in the legacy `extensions/` folder; a check run also discounts what `audit-repair.yml` would repair); `sandbox explain` for the main chat, a new chat and a scheduled job's run, compared with the recommended sandbox while the box keeps the mode `all`; on a customer box a difference is the owner's choice and the run notes it, internal boxes refuse it (a box whose person turned the sandbox off keeps that mode, and the run notes it); no listener outside loopback except sshd (and tailscaled on internal hosts). With `openclaw_gateway_sandbox_test` (`platform-customer-gateway sandbox-test`): a Gateway restart so it applies the saved model sign-in, then a real chat turn through the signed-in model: a shell probe that checks secret isolation, metadata isolation and the configured web policy; then the customer isolation gate, `files/isolation-test.py` (installed as `/usr/local/bin/openclaw-isolation-test`): the box's own R2 key must list its own backup bucket and be refused (401 or 403) on every other customer box's bucket and on `openclaw_gateway_isolation_buckets`, and every other customer box's chat name must answer with no sign-in only by the Access sign-in redirect (a refusal fails: it may be the box itself). Every box in `customers/` must be built, or the gate fails safe. It is read-only and prints bucket and host names only. With `openclaw_gateway_backup_now` (`platform-customer-gateway backup-now`): one stock `backup create --verify --to offsite`, an exact-point history check, then `backup list --from offsite`; the console's Back up now. With `openclaw_gateway_restore_test` (`platform-customer-gateway restore-test`), the restore gate: `files/restore-test.py` (installed as `/usr/local/bin/openclaw-restore-test`) makes a verified offsite backup, restores that exact key into a fresh folder and checks its chat history, starts it as a throwaway Gateway on loopback port 19789 with channels and automations off, needs `gateway status --require-rpc` and the same agent ids as the live config, then stops it and removes the folder. It prints counts only |

## Box settings

The rule (Samuel, 26 November 2026): lock only what keeps people away from
Arc Forge infrastructure and what the box needs to run. Never prescribe how a
person sets up their agent.

- `openclaw_gateway_enforced_settings` in `defaults/main.yml` is the one
  list of settings the role sets on every run. Each item has a reason. An
  item with `when` applies only on Limited Access boxes, boxes whose file says
  `model_default: plan`, or the internal team and maintenance boxes.
- Every other setting in the recommended setup is written once, when the box
  does not have it. After that it is the box's own. Examples include tool removals, elevated tools, the default model, dictation and memory.
- `openclaw_gateway_removed_settings` is deleted on every run.
- The run prints "Enforced settings put back" with each enforced setting it
  changed. Other settings are not touched and not listed.
- `filter_plugins/box_settings.py` does the merge.
  `tests/test-box-settings.py` changes every setting of a synthetic box and
  fails if the role changes one that is not on the list.

Members cannot change any setting: a config write needs `operator.admin`,
which only owners and administrators have. An owner or administrator may
change a safe default and takes that risk.

## Web search and the sandbox browser

New Gateways use the official Parallel plugin's `parallel-free` provider for
`web_search`. It needs no API key. Parallel receives the search objective and
queries and applies its free service limits. Box administrators can select
another provider or set `tools.web.search.enabled: false`.

Sandboxed chats can open public pages through the `browser` tool. The Gateway
starts a separate headed Chromium container with noVNC. Browser calls cannot
control the host browser. `sandbox-browser.yml` builds the image from checked
upstream inputs before the config is applied. Box administrators can turn it
off under `agents.defaults.sandbox.browser` or add `browser` to `tools.deny`.

All Box chats run sandboxed, including Limited Access administrators.
New Boxes use the full profile, `tools.alsoAllow: ["group:plugins"]` and
`tools.sandbox.tools.allow: ["*"]`. Add individual tool IDs to `tools.deny`
to remove them across sessions. For example, `["nodes", "ask_user"]`
removes those two tools. The wildcard includes future tools and replaces
OpenClaw's default sandbox denials. Plugin enablement, client support,
credentials, approvals and execution permissions still apply.

On the next settings apply, stock lists migrate to the wildcard. Custom
allowlists and user denials remain in effect. The old isolated template's
sole `local_browser` denial is removed with its stock tool list. Check the
plan for that exact combination if an owner also wanted that removal.
An omitted browser on a Box with saved browser settings becomes an explicit
browser denial. Existing browser and search settings remain in place.

Before rolling out to legacy Limited Access Boxes, check the installed
Knowledge plugin's sandbox support. The 2026.12.17 plugin rejects sandboxed
session callers. Administrator chat learning and HubSpot follow-ups that rely
on host access can stop working. Verify those workflows on the first affected
Box before expanding the rollout. Keep sandboxing and plugin checks enabled.

The config job builds the selected shell image before
publishing settings. The non-root tool image includes Python, Node, OCR,
spreadsheet and document tools. Use workspace virtual environments for pip.
The dedicated bridge permits public IPv4 HTTP and HTTPS and blocks host,
private and metadata destinations. Docker provides DNS. The role tests both
package registries before switching. Other existing stock boxes retain their
image and network. Limited Access retains its separate role policy.

## Memory: Knowledge and Lossless on every box

Every box, customer and internal, gets the same memory setup (Samuel, 17
November 2026, V1). All boxes use the [same release list](files/managed-plugins.json).
The [plugin policy](managed-plugins.md) covers updates and rollback. The
recommended setup gives the stock slots `memory: knowledge` (bundled
Knowledge, its maintenance on the box's time zone) and
`contextEngine: lossless-claw`, turns `memory-core` off and keeps memory
search to saved notes. Knowledge needs no embedding key. A role run gives an
existing box the parts of this setup it does not have; memory-core notes stay
on disk. On a customer box these are safe defaults the owner may change (Box
settings below); internal boxes keep memory fixed.

The playbook also checks from the gateway that the address answers 302 to
the Access login.

On internal boxes the role rejects explicit or cross-conversation-implied session sources with cold
storage (a customer box gets a note, not a stop), including per-agent/default recall and binding isolation.
Retired agents.list rosters fail closed for migration. It checks the merged target before
any setup stop/write, then reads the saved config in checks.yml. The focused
memory-scope tag is read-only and makes no Gateway call. Session-memory defaults
remain unchanged when cold storage is off. Haven's separate notes-only patch is
owned by [hosts/prod-arc-haven/memory](../../../hosts/prod-arc-haven/memory/README.md);
this customer role must not be applied to Haven.

## Shared support baseline

The recommended setup sets stock `mcp.sessionIdleTtlMs: 600000`, transferred from
`openclaw-deploy/profiles/gateway-baseline.md` at
`1dcbb948d15a8fab463b77fe67110f4d4eb947cb`. Idle session MCP children are
released after ten minutes; active leases remain protected by upstream. The next
use may pay MCP startup time. This does not migrate an existing installation or
prove its selected release. Reusable procedures now live in
[OpenClaw maintenance](../../../docs/operations/openclaw-maintenance.md).

## Recommended skills setup

This is the skill layout that every Gateway, Haven included, should have. The role installs Auto Review on the team profile and team-server/team-cloud builds.
It does not install other shared skills. OpenClaw loads [skill roots in order](https://docs.openclaw.ai/tools/skills#loading-order),
and a higher root hides the same name in a lower one. Keep every skill in the root
that its source updates.

| Skill kind | Root | Update |
| --- | --- | --- |
| Shared workflows ([openclaw/agent-skills](https://github.com/openclaw/agent-skills)) | `~/.agents/skills`, symlinks from that repository's `scripts/install-skills` | `git pull` in its checkout when no review runs |
| Bundled and plugin skills | The OpenClaw package | Gateway update |
| Product skills (OpenClaw, Platform) | `.agents/skills` of the checkout that the work runs in | That repository; Dependabot for `vendor/openclaw` |
| ClawHub skills | `<state-dir>/skills`, from `openclaw skills install` | `openclaw skills update` |
| Learned skills | Skill Workshop | Review with `openclaw skills workshop list` |

- The team role verifies the archive of a fixed `openclaw/agent-skills` commit and
  installs only Auto Review under `/opt/arcforge/autoreview`. It links the default
  Gateway user's skill root to the protected package without replacing an unmanaged
  installation. If the discovery path is occupied (even by a dangling link),
  activation fails; inspect and move that entry aside before retrying. A fresh
  check-mode run predicts installation but does not verify activation. For a
  custom state directory, use OpenClaw's managed skill installation
  or skill library; the default discovery link is not sufficient.
- Enable the bundled `autoreview` plugin and grant only `autoreview` in the designated
  agent's tool policy and sandbox allowlist, where used. Keep denies in force.
  Use OpenClaw's native read-only installed-skill resource with Docker; do not
  mount the source through a writable alias. Direct sessions do not get the bound tool.
- Enable the `beam` plugin only on a Gateway that receives Beam sessions.
- Do not copy a skill into `<workspace>/skills`. A copy there hides every update.
- Do not point `skills.load.extraDirs` at a private or retired repository.
- Do not record a host's live skill list here. The Gateway backup holds it.

### Auto Review acceptance

Run `bash ansible/roles/openclaw-gateway/tests/test-autoreview-docker.sh`
with the deployed sandbox image already present. This checks the archive pin,
Python and Git, and a disposable read-only mount. It does not test the plugin.

For the initial helper rollout, the disposable Gateway end-to-end test is
deferred, not passed. Revisit it when Octopool and Crabbox are ready. The
Docker package smoke test does not establish native plugin readiness.

For end-to-end acceptance, check a fresh installation in check mode, then apply twice on
a disposable team Gateway with an approved test model; the second apply must
leave the installer unchanged. Check that a regular unmanaged skill and a
dangling unmanaged link block activation without replacement. Use a fresh Docker session for a designated agent and
call the bound `autoreview` tool on a small synthetic repository change.
Require a complete helper-validated report and terminal status for the
sandbox diff, an admitted model, and an unchanged checkout. Check that a
direct session and an explicitly denied agent cannot invoke the tool, and
that a repository-local skill cannot replace the protected package. Record
the Platform revision, Gateway version, helper fingerprint, and outcomes.
Do not use production credentials or change the live Gateway for this test.

## Inputs

- `customers/<client id>.yaml` (the playbook loads every file, or one with
  `-e customer=<client id>`).
- `openclaw_gateway_controller_secrets`: a JSON file on the gateway, root
  only, with `tunnel_token`, `r2_access_key_id`, `r2_secret_access_key`.
  `sudo -n platform-customer-gateway check|apply|users|sandbox-test|backup-now|restore-test|model-login <client id> <commit>`
  (gateway-runner role) writes it for one run and deletes it after: the
  tunnel token from the customers stack's sensitive `host_secrets` output,
  the R2 key pair from `/etc/arcforge/secrets/customers/<client id>-backup.env`
  (tofu/customers README, Backup key). Run the playbook that way; the
  operator account has no root shell and no key to a customer host.

## Short jobs

Each part of `tasks/main.yml` has a tag for its area: `preflight`, `base`,
`openclaw`, `config`, `backups`, `tunnel` and `checks`. The service user and
host list tasks are `always`. On a customer box, `platform-customer-gateway
users` runs `preflight,config,checks` and `backup-now` runs
`preflight,config,backups,checks`; every other mode runs every tag.
`tests/test-short-jobs.py` lists the tasks of each set. A short job does not
run `no-tailnet.yml`, so its listener check allows tailscaled on a customer
host built before the tunnel-only change, as a check run does.

## Check mode

Every command that changes the host is skipped in check mode; the config
write shows its diff. A clean nightly `--check` means the host matches the
code. The nightly job itself is not built yet.

## Proof and live acceptance

`tests/test-recommended-setup.sh` checks the recommended setup with `openclaw config
validate` on the pinned release. Use the current CI results for lint and syntax proof.
The role has run on hosts; that history does not prove a new target or source cut.
Keep the exact job receipt and installed-byte checks for each deployment.
Confirm lifecycle behavior and the `security audit --json` result against the
installed OpenClaw version when the approved task requires live acceptance.
A source test or successful check mode does not prove a restore or activation.

## Many boxes per account

The playbook makes one host per box (customers/README.md, version 2). A
version 1 file is one box with its client ID. `openclaw_gateway_customer` is
the box: the file's fields, then the box's own, with `id` = box ID and
`account` = client ID. Every name takes the box ID.

An Arc Forge sign-in box (`login: arcforge`) has no staff list in git. The
role needs `openclaw_gateway_box_users` = `{users: [email], administrators:
[email]}`, which `platform-customer-gateway` reads from the box's Keycloak
groups (`/boxes/<box id>/operate` and `/administer`), plus every customer-account
member by default (Owners and Admins administer), less the box's
`/blocked` list, and passes as
`-e '{"box_users": ...}'` with `-e customer=<box id>`. No list or a staff
block stops the run before any host change. An empty list closes the box:
`allowUsers` is `["no-box-user@closed.invalid"]`, because OpenClaw reads an
empty `allowUsers` as everyone. The rendered setup:

| Setting | Arc Forge sign-in box | Version 1 `email_code` box |
|---|---|---|
| `trustedProxy.allowUsers` | exactly the box's users and administrators | `staff.emails`, or none for a domain |
| `identityScopes` | support and each box administrator: `operator.admin` | support only |
| `roles.default` | `member` (the list is always exact) | `observer` |

Open spike (c0test, before a real arcforge box): prove that the
`identityScopes` grant makes a box administrator an OpenClaw administrator
before their first sign-in. If it does not, the user sync sets the role with
`users.setRole` once the profile exists.

## Stays manual

The model OAuth sign-in: a person approves OpenAI's one-time code that
`sudo -n platform-customer-gateway model-login <client id> <commit>` shows
(stock `openclaw models auth login --provider openai --method device-code`).
On a version 1 `email_code` box, each person's first sign-in and role
(`users.setRole`). No embeddings key: Knowledge searches by keyword.

## Backup passphrase

Arc Forge holds it, so backups just work and a rebuilt host reads its old
backups (Samuel, 11 November 2026). The customer handles no key.

- Customers: OpenBao `secret/platform/customers/<client id>/backup-recovery`.
  `platform-customer-gateway` makes it on the first run that is not a check
  (create-only, CAS=0) and reads it on every later run and every new
  instance. A check never creates it.
- Internal hosts: their fixed paths, made once by the `keys` operation.
- `files/merge-secrets.py` refuses to run without it and refuses a different
  value on the host. One exception: a host that made its own passphrase
  before custody existed (c0test) may take the custody value only in a run
  that also moves backups to a new `backup_prefix`. The live config still
  names the old folder until the run writes the new one, so a retry after an
  interrupted run also passes. The old folder stays as it was.

## Team server box (source only)

A customer box whose customer file entry has `build: team-server`
(only the order runner writes it) keeps the customer profile:
the same sign-in, box users, support access, no tailnet and stock package
install. `openclaw_gateway_team_storage` adds the team storage rules to it:
preflight refuses any host change until root is ext4 and
`/srv/openclaw-worktrees` is a separate noatime Btrfs mount, the service
guard and memory limits are installed, and stock `worktreeRoot` points
there. An unknown `build` value is refused.

The role makes that mount for a catalogue team server (`tasks/team-layout.yml`),
before the storage check. `files/team-layout-plan.py` reads the disks and gives
one plan. The run log shows the disks (`tasks/team-disks.yml`) and the plan.

| Layout the plan finds | What the role does |
| --- | --- |
| The Btrfs mount exists | Nothing |
| Our filesystem exists, not mounted | Adds the fstab line and mounts it |
| Two or more empty disks of one size | Btrfs raid1 on them, label `openclaw-worktrees` |
| Mirrored root uses the whole disks | A Btrfs image file on root (`/var/lib/openclaw-worktrees.img`) of `openclaw_gateway_team_worktrees_image_gib` (400 GiB), only when root keeps 32 GiB free after it |
| Root disks have unpartitioned space | Refuses: no partition step is written |
| Root is not on raid1, or anything else | Refuses |

A refusal changes nothing on the host. `mkfs.btrfs` runs without force, so it
refuses a device that holds a filesystem. The image size is approved for
the one catalogue plan, `vbm-6c-32gb-amd` (2 x 960 GB NVMe, about 894 GiB in
Vultr `raid1`): 400 GiB of worktrees, and root keeps about 450 GiB. So a paid
order passes this step with no person. The Vultr `raid1` layout is not yet
seen on a real host. If the first order shows another layout (unpartitioned
space, spare disks of two sizes, root not on raid1), the step refuses and
changes nothing, and that layout needs its own reviewed step. Set the size
to 0 to stop every image.

## Internal team profile (source only)

The fixed team-gateway playbook admits only prod-arc-haven-02 / RoboForge.
It reuses the internal staff-role, Knowledge/Lossless and sandbox owners;
customers and Aegis keep their existing identities. Preflight refuses runtime
mutation until root is ext4 and a separate noatime Btrfs worktree mount exists
with at least 4 GiB free. The service user's drop-in beside the stock unit
(`~/.config/systemd/user/openclaw-gateway.service.d/20-team-storage.conf`)
refuses startup without that mount. It is not in `/etc/systemd/user`: stock
OpenClaw treats a root-owned unit drop-in as a sealed definition, so first
onboarding stopped (platform#1739). Stock worktreeRoot points only there. No layout or
fallback directory is created by the gate. G1 still owns mirror/persistence
proof. The team-only stock service drop-in now sets MemoryHigh=20G,
MemoryMax=24G, MemorySwapMax=1G and root-backed private TMPDIR. Preflight
requires 32 GiB root free (8 GiB temporary, 16 GiB initial restore staging,
8 GiB OS/state). This admission budget is not an aggregate disk quota;
measured capacity and live reboot/restore remain unproved. Customer and Aegis
service defaults are unchanged.

Offline team proof uses Ansible core 2.17.7:
python3 -I ansible/roles/openclaw-gateway/tests/test-team-profile.py
The ten actual preflight cases take about 20 seconds locally: they exercise
the real Ansible assertions and command failure path, not copied predicates.
No package, daemon, HTTP/WS service or live host is started by that proof.

## Team source build

Only prod-arc-haven-02 uses the stock git installer at a frozen official main
commit and the dev update channel. Customers and the disabled maintenance profile
keep their existing package installation. See [team source build](../../../docs/operations/team-source-build.md)
for source verification, supported updates, acceptance and recovery. A role rerun
refuses source/version drift; it never resets an existing checkout or substitutes
an older package from PATH.

## Customer backup history checks

New applies do not install backup timers. Existing schedules continue until
a coordinated single-agent backup-off job or full setup. Import and restore
also disable the inherited managed schedule. First reconcile current one-time
operations, in-flight uploads, host identity and any active exception. Only
the managed offsite job and its history and capture timers are in scope.
Check stock schedule state separately. A failed job can leave a partial
stop. Reconcile before further action and preserve all stored backups.
The Console and queue refuse new on and now requests. Existing operator
proof and retirement checks stay separate. The following describes existing timers.

Inspect `journalctl -u arcforge-backup-history.service` for failures. A passed upload
alone does not establish recovery. The timer checks the latest visible key and
does not backfill older keys or prove the schedule is fresh.

Back up now and the restore gate check their exact upload. Checks compare the
standard per-agent SQLite event payloads, ordering, parent links, active positions
and session bindings. They include the captured sequences and source events
through the manifest creation time. Later appends are allowed. A rewrite, reset
or missing history can prevent comparison. Investigate before retiring a source.
Empty history is reported separately. Legacy JSONL, custom agent directories,
cold stores and archives need separate verification.

Successful comparisons save private counts and a digest under
`~/.arcforge-history`, keyed by namespace and backup key, outside the state.
A named restore checks an existing receipt before startup. Older points, imports
and moves to another machine without a receipt report `unreferenced`.
Keep the existing recovery path for those points. The local receipt is neither
an independent custody record nor proof of attachments, Knowledge or Lossless.
Archive capture still compares the stopped state. No additional access is needed.

## Restore one normal R2 backup on another machine

Use the installed checker with `--restore-new-machine` for **private staging only**.
It uses stock OpenClaw backup restore with the original namespace and exact key.
It never creates a backup, lists other points, claims the source namespace,
initializes storage, starts the agent or replaces live state. The usual restore
switch first saves the current box. Do not use that switch for a read-only move.

### Caller contract

The trusted job owner must verify current owner or authorized admin approval,
the source box and backup, the empty destination and its pinned provider identity,
the installed version, the cost and expiry **before sending anything**. Hold the
destination lock. Only use an approved private delivery mechanism. This command
cannot authorize a transfer, issue credentials or create a new gateway route.
Never put a job in a shell command, disk file, log, chat or support ticket.

Run as the unprivileged service user on a clean, isolated managed machine with
the same service home, a trusted OpenClaw executable on PATH and cloud-init.
Use the authenticated two-way job stream described below. The full job fields are

- `job`, `source_id`, `target_id` — job UUID and two distinct provider instance UUIDs
- `target` — provisioned destination hostname, checked against the local machine
- `namespace`, `point` — original managed hostname and exact timestamped backup key
- `account`, `prefix` — R2 account ID and original single folder name. The bucket
  is the source box ID followed by `-gw-backups`.
- `expires` — integer UTC Unix seconds, no later than the job and reader deadlines
- `capture` — trusted evidence for the exact, unchanged object. Its `binding` must
  match `source_id`, `namespace`, `point`, `account` and `prefix`. Retain the
  matching private `.capture` record from Back up now or the capture timer. It includes the namespace, point, manifest SHA-256, supported
  database roles and a creation summary. Verify the original upload size
  against storage and retain evidence outside the source. Only the creation
  result lists volatile skips. Scheduled saves lacking that evidence are
  ineligible. Add only the verified binding. Require shared and agent SQLite,
  explicit empty PostgreSQL snapshots, no anchors and no companion profile.
  Never infer this inventory from current settings or accept user assertions.
  The sender must verify the immutable copy and restrict target network access
  to R2 with no database connectivity. Native restore can import a PostgreSQL
  export before returning. Stop before delivery if evidence or isolation is
  missing. Older saves without this evidence are unsupported by this operation.
- `reader` — temporary `accessKeyId`, `secretAccessKey`, `sessionToken` for read-only
  access to the marker and selected object, plus the source `passphrase` from
  recovery custody. The issuer must enforce this scope. Stop on a refused
  storage probe. Before delivery the issuer must confirm the temporary
  reader passes HeadBucket with the same two-object read limit. If this
  fails, stop without expanding access. Never substitute a writer or create a replacement key.

The first version accepts one agent in the normal state folder and refuses links,
skipped session transcripts and assets outside that folder. A private directory
`~/.arcforge-recovery` reserves the attempt. If it exists, reconcile the original
job before any further action. A failed or interrupted job can leave sensitive
partial data. Keep it isolated. Never retry automatically.

Require successful exit and matching `staged.json` beside `state/`. The file digest
describes what was extracted. A history match covers the supported transcript
tables only. Older captures without a history digest report unverified.
The caller must close the reader, compare the expected files and history,
replace credentials and validate dependencies before a full agent boot. Keep
channels, jobs and external actions disabled. Verify a private reply after
restart. Staging never permits a traffic switch or original server removal.

### Scheduled capture for a new test box

The schedule installer is disconnected while schedules are paused. The
previous opt-in used `openclaw_gateway_capture_schedule` on a dedicated
new customer test box with a fresh storage prefix. Existing schedules cannot
be converted here. Backup off disables both managed timers. Check that the
stock offsite schedule is disabled and exactly one timer is enabled.

The six-hour `arcforge-backup-capture.timer` runs native create with verification
and an explicit plaintext output inside private scratch. Reserve space for a
full copy plus the agent database. The helper reads the manifest, copies
only the standard config and agent database into private scratch, compares
the saved chats with the source at capture time and releases scratch. It
records the key, creation evidence and history digest in `~/.arcforge-history`.
It never restores or asks to prune. Monitor failed units and storage growth.
Reconcile partial files after interruption. Unsupported inventory or skipped
chat files can leave a stored object without a usable receipt. Collect each
receipt independently through the approved job before losing the source.
The target rechecks this history digest. Keep normal retention on existing boxes.

### Delivery and private startup

Use bounded, private, authenticated job pipes with no terminal, tracing,
stream logging or inherited secrets. Require Linux and OpenSSL 3. Use one
compact JSON line per message. The controller must verify the destination
and authenticate both ends throughout. Encryption alone cannot do this.

1. Send the approved job without `reader` to `--restore-new-machine`. It
   returns a public certificate and order digest. Pin the SHA-256 of the
   exact ASCII PEM bytes from that authenticated target in the job record.
2. Run `--seal-recovery` on the trusted sender with `job` (including reader),
   `recipient` (the returned object) and `pin` (the recorded hex digest).
   Forward its single encrypted response unchanged over the same authenticated
   stream within five minutes and before expiry. The enclosed checksum detects
   transport damage only. The one-use private key lives in memory on the target.
   A disconnected job stops. Reconcile the result and close the reader on every exit.
3. After independent file checks and confirmed reader closure, the approved
   host supervisor may invoke `--isolated-boot` with private input containing
   `job`, `target_id`, independently checked staged `sha256`, a fresh boot
   deadline `expires` and verified `reader_closed: true`. No reader goes to boot.
   The transient unit runs the internal probe with only loopback. It copies the
   standard workspace and optional knowledge folder, uses the recovered agent ID
   and fresh settings, and excludes the old agent database and credentials.
   Only use sanitized test content. The checker stops the private Gateway after
   RPC and leaves the original staged folder intact. Inspect the unit exit,
   boot attempt and `private.json`. A second start is refused.

An RPC pass leaves chat usability, dependencies, model reply and routing unproven.
No operator allowlist, live delivery path or permission is added here.
