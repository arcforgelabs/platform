# platform

All Arc Forge infrastructure as code, and the tracker for building it. Merge is the deploy. Read [VISION.md](VISION.md) first.

## Status

Bootstrap. The first real stacks are live: `tofu/tailscale` and `tofu/xforge-b2` apply on merge (GitOps 3, platform#18, gate passed 25 October 2026). The gateway runner plans every pull request. It applies on merge only the stacks in `APPLY_STACKS` (`.github/workflows/plan.yml`), and writes their deploy records. Every other live change gets a deploy record issue by hand ([docs/tracking.md](docs/tracking.md)).

## What lives here

| Path | What it holds | State |
|---|---|---|
| `tofu/` | OpenTofu stacks for every provider resource: Linode, Cloudflare, Tailscale, GitHub, the OCE cluster. One encrypted state file per stack. | Started: [`tofu/bootstrap`](tofu/bootstrap/README.md) (per-stack state buckets and the deploy log), [`tofu/github`](tofu/github/README.md) (the `main` ruleset), [`tofu/oce-canary`](tofu/oce-canary/README.md), [`tofu/prod-forge-openbao`](tofu/prod-forge-openbao/README.md), [`tofu/tailscale`](tofu/tailscale/README.md) (the tailnet policy, live and applied on merge since 25 October 2026), [`tofu/xforge-b2`](tofu/xforge-b2/README.md) (X Forge's backup bucket, live and applied on merge since 25 October 2026), [`tofu/xforge-p4-backup`](tofu/xforge-p4-backup/README.md) (its R2 replacement, not applied yet, platform#149), [`tofu/customers`](tofu/customers/README.md) with [`modules/customer-gateway`](tofu/modules/customer-gateway/README.md) (one Gateway per [`customers/`](customers/README.md) file, not planned yet), [`tofu/estate`](tofu/estate/README.md) (the no-hand-builds check: every live server must be named in code, platform#199; not planned yet), [`tofu/vultr-identities`](tofu/vultr-identities/README.md) (main Vultr account service users, least ACLs, keys placed on the gateway; not applied yet), [`tofu/retire`](tofu/retire/README.md) (deletes by code: import, then destroy) |
| `clusters/` | What Flux installs in each Kubernetes cluster. | Not started |
| `ansible/` | Roles for the hosts outside the cluster: the gateway, OpenBao, monitoring, and the customer hosts until they retire. | Started: [`roles/openbao`](ansible/roles/openbao/README.md), [`roles/gateway-runner`](ansible/roles/gateway-runner/README.md) (live on prod-forge-gateway; last run 25 October 2026, Deploy #141), [`roles/openclaw-gateway`](ansible/roles/openclaw-gateway/README.md) (not run yet) |
| `secrets/` | SOPS-encrypted bootstrap secrets only. Most other secrets move to OpenBao; **exception (Ark):** the read-only export tool's Tailscale client lives in Bitwarden Secrets Manager under machine account `tailscale-policy-read` (design §3.4 / R3), not in OpenBao and never in git. Stack keys (state, plan and apply) are files on prod-forge-gateway in `/etc/arcforge/secrets/platform/`, never in git. | Started: [`age-recipients/`](secrets/age-recipients/README.md), public keys only. `.sops.yaml` holds named placeholders until those keys exist. `tofu-state/<stack>.sops.yaml`: one OpenTofu state passphrase per stack |
| `versions.yaml` | Every tool, with its version and checksum. | [Started](versions.yaml): the gateway runner installs the tools from it |
| `scripts/` | Repo tooling: `status-board.py` renders the status board from the issues and an export of the decisions inbox. `yubikey-setup.sh` sets up each YubiKey's age and SSH keys. `openbao/` holds the OpenBao bootstrap, init and gate scripts; the OpenBao host stack runs through `platform-tofu` like every stack. `cloudflare/mint-token`, `b2/mint-key` and `linode/mint-token` mint provider keys on the gateway (the Linode parent is YubiKey-held: `linode/with-parent`, and `yubikey-pin-window` opens a terminal on the desktop for its PIN when an agent runs it); `tailscale/place-oauth-client` moves a console-made Tailscale client to the gateway with no paste. | Started |
| `docs/` | How this repo is used, and the architecture maps used to steer the upgrade. Runbooks and wider docs stay in arcforgelabs/infrastructure. | [tracking.md](docs/tracking.md), [proof standard](docs/proof-standard.md), [architecture maps](docs/architecture/maps/README.md), [Tailscale IaC + YubiKey design](docs/tailscale-iac-yubikey-design.md) (review), [SSH exceptions](docs/ssh-exceptions.md), [tag exceptions](docs/tag-exceptions.md), [hardware](docs/hardware.md), [workstations as code](docs/workstations.md), [golden workstation rebuild](docs/workstation-rebuild.md), [remote desktop](docs/remote-desktop.md), [GitHub alignment with upstream](docs/github-alignment/README.md), [secret register](docs/secrets/README.md) |

## Where things are

- **Next estate import gaps:** [Cloudflare cutover draft and inventory stub](docs/plans/cloudflare-estate-cutover.md) (arcforgelabs/platform#199, arcforgelabs/platform#20). Code review only; the live inventory is not read yet.
- **Work and deploys:** issues in this repo, grouped by milestone. How: [docs/tracking.md](docs/tracking.md).
- **Status board:** [Platform Build](https://claude.ai/artifact/Ga4Uv5TaerEHsNmi2JsCLE), a private page for Samuel, generated from these issues by `scripts/status-board.py`.
- **Design:** [GitOps Plan](https://claude.ai/artifact/TbXFgVhPSxYBDCHC6LiuRS) and [Keys and Trust](https://claude.ai/artifact/DLT5rsvJokyxqxnMkGzpmS), whose views include the security end design. Start from the [Arc Forge Hub](https://claude.ai/artifact/AnhU499oL8fWsr97wmii9y), which lists every page. They are private pages for Samuel; the decisions in them land here as issues. The vendor landscape and the system map live in [docs/architecture/maps](docs/architecture/maps/README.md).
- **Documentation and runbooks:** arcforgelabs/infrastructure.
- **Issues and pull requests:** [CONTRIBUTING.md](CONTRIBUTING.md) and `.github/pull_request_template.md`.
- **Suppliers:** a new tool, even a free one, needs an approved `Supplier change:` issue in arcforgelabs/business first.

## Rules that do not bend

- No secret value in git, an issue, a PR or a log. Names and ids only.
- Privileged provider writes run from prod-forge-gateway, never a workstation (infrastructure `SECURITY.md`, Deployment Assumptions).
- Production changes through a merged PR. A manual change needs a `break-glass` issue first and a PR within 24 hours.
