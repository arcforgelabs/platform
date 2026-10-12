# OCE canary on Azure

The OpenClaw Enterprise canary (business#78, platform#19): an AKS cluster in
Australia East, subscription `openclaw-enterprise-prod`, resource group
`rg-oce-canary`.

| Stack | What it holds | State |
|---|---|---|
| `state/` | Storage account `arcforgeocecanarytf` and container `tfstate`: Entra ID only (no shared keys), reachable only from prod-forge-gateway, versioned with 30-day soft delete | Its own container, `oce-canary/state.tfstate` |
| `cluster/` | AKS `aks-oce-canary`: Kubernetes 1.35, Free tier, Entra ID sign-in only with Azure RBAC (no local accounts), Cilium for NetworkPolicy, API reachable only from prod-forge-gateway. Pools `control` (1 × `Standard_D2as_v7`, `oce-role=control`) and `agents` (1 × `Standard_D4as_v7`, `oce-role=agents`) | `oce-canary/cluster.tfstate` |

## Identity

Both stacks run as the service principal `oce-canary-gateway`. Its roles stop at
`rg-oce-canary`: Contributor, Storage Blob Data Contributor and Azure Kubernetes
Service RBAC Cluster Admin. AKS makes and manages the node resource group
`rg-oce-canary-nodes` itself. The service principal, its certificate and the
resource group come from one Microsoft sign-in through infrastructure
`servers/operator-agent/prepare_azure.py bootstrap`. That run also rotates the
certificate (90 days).

The canary's budget alert is on the subscription, not in these stacks: most of
the cost sits in the node resource group, which the service principal cannot
see.

## Running a stack

Until the GitOps runner exists (platform#17), stacks run on prod-forge-gateway
from a copy of a merged commit, as root, through
[`scripts/tofu-azure-gateway.sh`](../../scripts/tofu-azure-gateway.sh). It runs
pinned OpenTofu 1.12.6 in a container and signs in with the certificate.

```bash
dir=$(mktemp -d /root/platform.XXXX)
git -C ~/repos/platform archive origin/main | tar -x -C "$dir"   # on the gateway, or pipe it over SSH
cd "$dir"
scripts/tofu-azure-gateway.sh tofu/oce-canary/cluster init -input=false
scripts/tofu-azure-gateway.sh tofu/oce-canary/cluster plan -out=tfplan
scripts/tofu-azure-gateway.sh tofu/oce-canary/cluster apply tfplan
```

Every live apply gets a deploy record (docs/tracking.md).

## First run only: the state stack

The state stack keeps its state in the container it creates, so the first apply
uses local state, then moves it:

1. `printf 'terraform {\n  backend "local" {}\n}\n' > tofu/oce-canary/state/backend_override.tf`
2. `init`, `plan -out=tfplan`, `apply tfplan` on `tofu/oce-canary/state`.
3. `rm tofu/oce-canary/state/backend_override.tf`, then
   `init -migrate-state -force-copy`. Check that `oce-canary/state.tfstate`
   exists in the container, then delete the local `terraform.tfstate`.

When GitOps 2 (platform#17) brings the encrypted R2 state bucket, both stacks
move there with `init -migrate-state`. OpenTofu state encryption comes with it.
Until then the state is protected by the storage account's network rule and
Entra-only access.

## Not in these stacks yet

- External PostgreSQL for OCC (Azure Database for PostgreSQL), Envoy Gateway,
  cert-manager and the OCE chart. They come next, the Kubernetes parts through
  Flux (`clusters/oce-canary`).
- Node images with OCE's Codex seccomp profile: only needed for dedicated Codex
  Agents, not embedded OpenClaw.
