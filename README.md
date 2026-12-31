# platform

All Arc Forge infrastructure as code, and the tracker for building it. Deployments are explicitly cut by an operator; merge does not deploy. Read [VISION.md](VISION.md) first.

[Server retirement](docs/operations/server-retirement.md) is the first lifecycle operation being separated from software releases. The target is one approval in under 30 seconds with no per-server PR or deployment. The operation is under development.

**This repository is public.** Use made-up data in code, issues, tests and logs.
Keep customer records and staff approvals in private systems. See the
[code and data contract](docs/code-data-contract.md) and
[shared code guide](CONTRIBUTING.md#shared-code-from-platform-core).

## Status

Building (4 Nov 2026): 22 of 28 steps of the master build order are done. Live from this repo: prod-forge-gateway, OpenBao (prod-forge-openbao) with its unseal box being started, the staff Keycloak, the customer sign-in at `accounts.arcforge.au` (step 5.1), wazuh-1, and the tailnet policy. No workflow plans or applies; operators plan by hand on the gateway with `sudo -n platform-tofu plan`. Every deployment is a separate explicit gateway operation for reviewed main source, a selected target and a Deploy record; retain the existing authority, queue and admission gates ([docs/gateway-access.md](docs/gateway-access.md#manual-deployment-cuts)). Dated state: [docs/handover/state.md](docs/handover/state.md).

**New agent?** Start at [docs/handover/README.md](docs/handover/README.md).

## What lives here

| Path | What it holds | State |
|---|---|---|
| `ui/` | The Platform console front end (`platform.arcforge.au`): React app, Cloudflare Worker and Keycloak sign-in theme. Moved from `arcforgelabs/console` on 11 Nov 2026. [`tofu/console`](tofu/console/README.md) deploys it. | Started: [`ui/README.md`](ui/README.md) |
| `extensions/` | Follow the [shared code guide](CONTRIBUTING.md#shared-code-from-platform-core) for plugin ownership and release checks. | [Plugin list and checks](extensions/README.md) |
| `tofu/` | OpenTofu stacks for infrastructure under their ownership, including Linode, Cloudflare, Tailscale, GitHub, the OCE cluster. One encrypted state file per stack. | Started: [`tofu/bootstrap`](tofu/bootstrap/README.md) (per-stack state buckets and the deploy log), [`tofu/github`](tofu/github/README.md) (organization baseline source, activation blocked; Platform product rules and labels), [`tofu/prod-forge-gateway`](tofu/prod-forge-gateway/README.md), [`tofu/keycloak-host`](tofu/keycloak-host/README.md) and [`tofu/keycloak`](tofu/keycloak/README.md) (customer sign-in, live 4 Nov 2026), [`tofu/staff-keycloak-host`](tofu/staff-keycloak-host/README.md) and [`tofu/staff-keycloak`](tofu/staff-keycloak/README.md), [`tofu/wazuh-host`](tofu/wazuh-host/README.md) (wazuh-1), [`tofu/ci-runner`](tofu/ci-runner/README.md) (the own GitHub Actions runner box, a new container per job; not applied yet), [`tofu/chatwoot-host`](tofu/chatwoot-host/README.md) (chatwoot-1, the Chatwoot support desk; not applied yet), [`tofu/box-images`](tofu/box-images/README.md) (baked Vultr images for team cloud boxes; not applied yet), `tofu/grafana`, Cloudflare edge stacks ([`tofu/edge-rules`](tofu/edge-rules/README.md), [`tofu/edge-logs`](tofu/edge-logs/README.md), [`tofu/zone-security`](tofu/zone-security/README.md), [`tofu/docs-site`](tofu/docs-site/README.md), [`tofu/website`](tofu/website/README.md) (arcforge.au on a Worker, not applied yet)), [`tofu/octopool`](tofu/octopool/README.md) (default-closed public maintainer relay source; activation pending), [`tofu/stripe`](tofu/stripe/README.md) (sandbox products, draft prices and the console webhook; not applied yet), [`tofu/oce-canary`](tofu/oce-canary/README.md), [`tofu/prod-forge-openbao`](tofu/prod-forge-openbao/README.md) (OpenBao and its transit unseal box), [`tofu/tailscale`](tofu/tailscale/README.md) (the tailnet policy, live since 25 October 2026; subsequent deployments require an explicit cut), [`tofu/xforge-p4-backup`](tofu/xforge-p4-backup/README.md) (its R2 replacement, not applied yet), [`tofu/customers`](tofu/customers/README.md) with [`modules/customer-gateway`](tofu/modules/customer-gateway/README.md) (one Gateway per [`customers/`](customers/README.md) file, not planned yet), [`tofu/estate`](tofu/estate/README.md) (estate inventory and ownership checks), [`tofu/vultr-identities`](tofu/vultr-identities/README.md) (main Vultr account service users, least ACLs, keys placed on the gateway; not applied yet), [`tofu/retire`](tofu/retire/README.md) (deletes by code: import, then destroy) |
| `clusters/` | What Flux installs in each Kubernetes cluster. | Not started |
| `ansible/` | Roles for the hosts outside the cluster: the gateway, OpenBao, monitoring, and the customer hosts until they retire. | Started: [`roles/gateway-runner`](ansible/roles/gateway-runner/README.md) (live on prod-forge-gateway; installed by `platform-role-self`, last run 4 Nov 2026 in queue #713), [`roles/openbao`](ansible/roles/openbao/README.md), `roles/openbao-agent`, [`roles/keycloak`](ansible/roles/keycloak/README.md), `roles/staff-keycloak`, `roles/wazuh-manager`, `roles/security-agent`, [`roles/openclaw-gateway`](ansible/roles/openclaw-gateway/README.md) (customer Gateways; c0test is the recommended setup test host), `roles/workstation` |
| `secrets/` | SOPS-encrypted bootstrap secrets only. Other secrets live in OpenBao (Bitwarden Secrets Manager was emptied on 3 Nov 2026, #30). Stack keys (state, plan and apply) are files on prod-forge-gateway in `/etc/arcforge/secrets/platform/`, never in git. | Started: [`age-recipients/`](secrets/age-recipients/README.md), public keys only. `.sops.yaml` holds named placeholders until those keys exist. `tofu-state/<stack>.sops.yaml`: one OpenTofu state passphrase per stack |
| `catalogue/` | The box products a paid order may build, and the accounts a test-mode order may build for. The order runner reads it from main. | Started: [`catalogue/`](catalogue/README.md), draft prices until Samuel locks them |
| `versions.yaml` | Every tool, with its version and checksum. | [Started](versions.yaml): the gateway-runner role installs the tools from it |
| `scripts/` | Repo tooling: `status-board.py` renders the status board from the issues. `yubikey-setup.sh` sets up each YubiKey's age and SSH keys. `openbao/` holds the OpenBao bootstrap, init and gate scripts; the OpenBao host stack runs through `platform-tofu` like every stack. `cloudflare/mint-token`, `b2/mint-key` and `linode/mint-token` mint provider keys on the gateway (the Cloudflare master and the Linode parent are read from OpenBao after one staff approval; `yubikey-pin-window` opens a terminal on the desktop for a YubiKey PIN when an agent runs a step that needs one); `tailscale/place-oauth-client` moves a console-made Tailscale client to the gateway with no paste. | Started |
| `docs/` | How this repo is used, and the architecture maps used to steer the upgrade. Active infrastructure runbooks live here too; [operations ownership](docs/operations/README.md) maps predecessors and retained consumers. | [agent handover](docs/handover/README.md) (draft) and [dated state](docs/handover/state.md), [tracking.md](docs/tracking.md), [gateway access for agents](docs/gateway-access.md), [architecture maps](docs/architecture/maps/README.md), [Tailscale IaC + YubiKey design](docs/tailscale-iac-yubikey-design.md) (review), [SSH exceptions](docs/ssh-exceptions.md), [tag exceptions](docs/tag-exceptions.md), [hardware](docs/hardware.md), [workstations as code](docs/workstations.md), [recommended workstation rebuild](docs/workstation-rebuild.md), [remote desktop](docs/remote-desktop.md), [GitHub alignment with upstream](docs/github-alignment/README.md), [secret register](docs/secrets/README.md), [code and data contract](docs/code-data-contract.md) |

## Where things are

- **Work and deploys:** issues in this repo, grouped by milestone. How: [docs/tracking.md](docs/tracking.md).
- **Status board:** Platform Build, a private page for Samuel, generated from these issues by `scripts/status-board.py`.
- **Design:** the GitOps Plan and Keys and Trust pages, whose views include the security end design, and the Arc Forge Hub, which lists every page. They are private pages for Samuel; the decisions in them land here as issues. The vendor landscape and the system map live in [docs/architecture/maps](docs/architecture/maps/README.md).
- **Documentation and runbooks:** [operations](docs/operations/README.md), including [OpenClaw maintenance and recovery](docs/operations/openclaw-maintenance.md) and [Access team rename](docs/runbooks/access-team-rename.md).
- **Issues and pull requests:** [CONTRIBUTING.md](CONTRIBUTING.md) and `.github/pull_request_template.md`.
- **Report a weakness:** [SECURITY.md](SECURITY.md).
- **Suppliers:** a new tool, even a free one, needs an approved `Supplier change:` issue in arcforgelabs/business first.

## Rules that do not bend

- No secret value in git, an issue, a PR or a log. Names and ids only.
- Privileged provider writes run from prod-forge-gateway, never a workstation ([Platform safeguards](AGENTS.md#platform-safeguards)).
- Production changes through a merged PR. A manual change needs a `break-glass` issue first and a PR within 24 hours.
