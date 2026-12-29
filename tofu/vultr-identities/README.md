# vultr-identities

Machine identities on the **main** Vultr account (organisation "Arc Forge
Labs"). The staff identity box is in its own Google Cloud project,
not here (`tofu/staff-keycloak-host`).

Each identity is a Vultr **service user**: API only, no console sign-in, only
the ACLs its job needs, its own key in its own env file on the gateway.

```text
Samuel (YubiKey, console)                         prod-forge-gateway (root)
  owner API key, one apply only ──place──> apply/vultr-identities.env
                                              │ platform-tofu apply tofu/vultr-identities <main commit>
                                              v
                              Vultr service users  svc-estate-read   subscriptions_view
                                                   svc-work-gateway  provisioning, subscriptions(+_view), firewall
                                                   svc-wazuh-host    provisioning, subscriptions(+_view), firewall
                                                   svc-testbox       provisioning, subscriptions(+_view)
                                              │ keys in the encrypted state
                                              v 1166 order-vultr-keys SHA (fixed order identities only)
                 plan/estate.env  apply/work-gateway.env  apply/wazuh-host.env  apply/testbox.env
Samuel (console): each user's API access = the gateway's two addresses; owner key deleted
```

| Identity | Vultr ACLs | Key goes to | Used by |
|---|---|---|---|
| `estate-read` | `subscriptions_view` | `plan/estate.env` as `TF_VAR_vultr_api_key` | `tofu/estate`, the plan that fails on unknown servers |
| `work-gateway` | `provisioning`, `subscriptions`, `subscriptions_view`, `firewall` | `apply/work-gateway.env` as `VULTR_API_KEY` | [`tofu/work-gateway`](../work-gateway/README.md) (scaffold; not applied) |
| `wazuh-host` | `provisioning`, `subscriptions`, `subscriptions_view`, `firewall` | `apply/wazuh-host.env` as `VULTR_API_KEY` | `tofu/wazuh-host` (PR #189) |
| `testbox` | `provisioning`, `subscriptions`, `subscriptions_view` | `apply/testbox.env` as `VULTR_API_KEY` | [`scripts/testbox`](../../testboxes/README.md), the Internal test-box sweep |
| `customers-read` | `subscriptions_view` | `plan/customers.env` as `TF_VAR_vultr_api_key` | `tofu/customers` plans that hold a team server |
| `customers` | `provisioning`, `subscriptions`, `subscriptions_view`, `firewall` | `apply/customers.env` as `TF_VAR_vultr_api_key` | `tofu/customers` applies: team server bare metal hosts and team cloud instances. The [disposable retirement trial](../../docs/operations/server-retirement.md) uses this installed identity for its own registered test resources |
| `ci-runner-read` | `subscriptions_view` | `plan/ci-runner.env` as `VULTR_API_KEY` | [`tofu/ci-runner`](../ci-runner/README.md) plans |
| `ci-runner` | `provisioning`, `subscriptions`, `subscriptions_view`, `firewall` | `apply/ci-runner.env` as `VULTR_API_KEY` | `tofu/ci-runner` applies: ci-runner-1 and its firewall group |
| `chatwoot-host-read` | `subscriptions_view` | `plan/chatwoot-host.env` as `VULTR_API_KEY` | [`tofu/chatwoot-host`](../chatwoot-host/README.md) plans |
| `chatwoot-host` | `provisioning`, `subscriptions`, `subscriptions_view`, `firewall` | `apply/chatwoot-host.env` as `VULTR_API_KEY` | `tofu/chatwoot-host` applies: chatwoot-1, the Chatwoot support desk, and its firewall group |

## What the code refuses

`variables.tf` fails the plan if an identity asks for `manage_users`,
`billing`, `support`, `abuse`, `upgrade` or `dns`, if a `plan/` key can do
more than view, if a key would go outside the secrets folder, or if two
identities share an env file. `tests/plan.tftest.hcl` proves each refusal.

## What Vultr cannot do, so we say it plainly

- **ACLs are account wide.** `svc-wazuh-host` can change every server in the
  main account, not only wazuh-1. Separate users still give each job its own
  key, its own line in the Vultr audit log, and a revoke that hits one job.
  Vultr's newer organisation policies (`vultr_organization_policy`) may scope
  by resource; we move to them once their actions are documented and tested.
- **The API IP allowlist is console only.** The Vultr API has no call for a
  user's API access control, so step 5 below is a console step.
- **Making users needs a key that can make users,** and such a key can make
  itself an owner. So no such key is kept. Samuel's owner key exists for one
  apply and is deleted after it.

## Apply

On the gateway that will use the keys: **prod-forge-gateway**, at step 5
of its swap (`tofu/prod-forge-gateway/README.md`), so every key is made on
the new host and none is copied. Each live step has a journal.

| # | Who | Step |
|---|---|---|
| 1 | Agent | This pull request merges. Apply `tofu/bootstrap` (the bucket `arcforge-platform-tfstate-vultr-identities`). `platform-tofu new-state-key tofu/vultr-identities`, merge the SOPS file. Mint its R2 keys into `apply/vultr-identities.env` |
| 2 | **Samuel** | Vultr console, YubiKey: turn on the owner API key, API access = the gateway's IPv4 /32 and IPv6 /128 only. Click Copy. The agent places it in `apply/vultr-identities.env` as `VULTR_API_KEY` over SSH stdin, never pasted or printed (the `scripts/tailscale/place-oauth-client` pattern) |
| 3 | Agent | `1118 tofu-apply-vultr-identities <main commit> <add> <change>`. Before any write, `platform-reviewed-apply` checks the plan against its reviewed list for this stack (`EXACT`): each create is a listed address, and each update is a listed user whose only change is the listed ACL names. It prints each line, then applies. A listed ACL change that the user already holds (a console grant) counts as done |
| 4 | Agent | `1166 order-vultr-keys SHA (fixed order identities only)`, the commit of step 3. It requires the already-installed source of step 3, reads the outputs through its registered fixed-state child, never the checkout, and prints names, user ids, ACLs and files only |
| 5 | **Samuel** | Vultr console, Users: for each `svc-*` user, API access = the same two addresses. (Or the agent does it in Samuel's signed-in browser, with his yes.) Check each shows as a service user |
| 6 | **Samuel**, then agent | Samuel deletes the owner API key (or turns owner API off) in the Vultr console. Then `1166 order-remove-key-vultr-owner`: it asks Vultr with the key first, and removes the `VULTR_API_KEY` line only when Vultr refuses it (401 or 403). If Vultr still takes the key, the line stays and the job stops: turn the key off, run the line again. So a live owner key is never left behind unseen |
| 7 | Agent | Prove each key: the estate plan lists the Vultr servers; a `tofu/wazuh-host` plan reads. Journal with user ids, never keys |

For full-estate placement, Samuel uses the existing ordinary hardware-key
sudo -n vultr-place-keys --commit SHA (the step3 SHA). The Arc order-vultr-keys
owner above is deliberately narrower: its fixed order-runner identity set,
not all identities. Both use installed source and a registered fixed-state
output child, never a checkout; neither prints key values.

Between applies this stack has no key at all, so it has no plan keys.

## Change or rotate

Any change (a new identity, a rotated key) repeats steps 2 to 6, and its pull
request sets the stack's `EXACT` list in `platform-reviewed-apply` (and its
gateway release) to the exact addresses and ACL changes it makes. Ordinary
hardware-key operators retain interactive apply and single-resource destroy,
from already-installed source only. Standalone placement supports existing
identity selection/borrowing after validation; no provider output is printed.
A new ACL still requires review and native approval.

## Email addresses

Vultr wants an email per user: `vultr-<identity>@arcforge.au`. No mailbox,
group or alias may exist at these addresses (a reset mail would be a way in);
Google Workspace bounces them. A service user cannot sign in to the console
anyway.

## Tests

Offline, with fake providers:

```bash
cd tofu/vultr-identities
tofu init -backend=false -input=false
tofu test
python3 ../../scripts/vultr/test-place-keys
```

Standalone vultr-place-keys --commit SHA [--only ID] [--to apply/STACK.env]
retains its existing ordinary hardware-key sudo admission. It acquires an
installed source/operation-bound parent and fixed identity-state output child;
there is no direct source-helper or arbitrary ancestor exception.

Without --commit, standalone placement selects the successfully installed
snapshot. An operator checkout or .platform-approved-source marker does not
choose code. Native admission requires a freshly qualified ordinary hardware
SSH session; root automation uses its existing narrow order owner instead.
