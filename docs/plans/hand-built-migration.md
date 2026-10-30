# Move every hand-built deployment into code

Tracker: platform#199. Check: [`tofu/estate`](../../tofu/estate/README.md).
Source list: the [Deployment Map](https://claude.ai/artifact/FhRiAKQcarZ9G5XvMGJdCn)
(26 Oct 2026, from repository files; providers not queried).

## Rules (Samuel, 26 Oct 2026)

1. A hand-built server is a red flag. Every deployment goes into code, so we
   can audit it like an application written in HTML.
2. An item that is not in the current plan and has no known purpose is
   deleted and shredded. Only what is needed is built again, from code.

With the standing rules: one job per box; latest Ubuntu (26.04) unless a
vendor needs older; one active SSH door per box (platform#194); boxes with
secrets wait on OpenBao (platform#193); start from zero, no old data moved;
privileged writes only from prod-forge-gateway with a Deploy record; every
live change waits on Samuel's go.

## How a hand build leaves

```text
                   known purpose?
hand-built box ───────┬──────────── yes ──> new box from code (tofu + Ansible + SOPS)
                      │                     ──> move the job, re-mint its keys
                      │                     ──> delete the hand build (Deploy record)
                      └──────────── no ───> delete and shred (Deploy record)
```

We do not import a hand build into OpenTofu. Import keeps what was made by
hand (packages, files, keys) and only hides it. A rebuild proves the code.

## Customer access status

The old gateway and its customer WireGuard lane are gone. The replacement
lane is not built yet. [Step 5.2 of #215](https://github.com/arcforgelabs/platform/issues/215)
tracks customer Gateways from customer files under #117. See
[current access](../customer-access.md) for the proposed interim Haven route.
Horizon and Embark have no operator path yet.

## Order (highest risk first)

| # | Deployment | Vendor | Today | Path | Owner | Waits on |
|---|---|---|---|---|---|---|
| 1 | Vultr work gateway | Vultr | No code, no record | Find it with the estate plan. Then `tofu/work-gateway` (Vultr, approved for high-performance, #176) plus the openclaw-gateway role; rebuild, then delete the old one | This plan | Estate plan keys; OpenBao for its secrets |
| 1 | prod-forge-gateway (old Linode 95292482) | Linode | Destroyed 27 Oct 2026 | Done. The host built from code is the apply host (pull requests #345 and #373). Deploy record #292 destroyed the old host. The host built from code does not run LiteLLM, Caddy, the customer WireGuard edge or the alert receiver. | #150, #292 | — |
| 2 | prod-monitoring | Linode | Scripts; SSH open to the internet (infrastructure#306). Marked retire in the estate register | Delete. Grafana Cloud is the monitoring system (#155). RustDesk has no relay or ID server ([remote desktop](../remote-desktop.md), pull requests #410 and #386) | #155 | The box is still in the estate register as retire |
| 3 | prod-horizon, prod-embark | Linode | By hand; customer data | New `customers/<name>.yaml` each, start from zero (#117). Rename the old box to `<label>-hand` first (Linode labels are unique), then delete it | #117 | First customer file; OpenBao |
| 4 | prod-forge-postgres | Linode | Deleted 27 Oct 2026 | Done. Deploy record #327. | #327 | — |
| 4 | Recovery drill box | Linode | Exists? (infrastructure#302) | If the estate plan finds it: delete and shred (rule 2) | This plan | Estate plan |
| 4 | Old hub backups | Backblaze B2 | No code | Delete and shred (rule 2; no Backblaze) | Map section 04 | Samuel's go |
| 5 | prod-golden | Linode | Deleted 27 Oct 2026 | Done. Deploy record #291. The customer-gateway module is the reference. | #291 | — |
| 5 | login-test | Linode | Deleted 27 Oct 2026 | Done. Deploy record #325. No known purpose. | #325 | — |
| 5 | operator-agent | Linode | Deleted 27 Oct 2026 | Done. Deploy record #326. Agents do not join the tailnet (#194). | #326 | — |
| 6 | prod-arc-haven | Linode | By hand | Handover to the Cloud claws project: a customer file like any other (#127). Security fixes only from here | Cloud claws | Their plan |
| 7 | Cloudflare zones, Access, tunnels | Cloudflare | By hand in the dashboard | Import into OpenTofu (GitOps step 5, #20); edge rules in `tofu/edge-rules` (#191) | #191, #20 | — |
| 8 | Grafana Cloud | Grafana Labs | By hand | `tofu/grafana` (#189) | #189 | — |
| 9 | Runner VMs, Windows graphics machine | Workstation | Scripts | Workstations as code (#173, #168) | #173 | — |

Cloudflare is the one place where import is right: zones and DNS records
hold no hand-made software, and deleting a zone breaks mail and sites.

## Keys for the Vultr rows

The Vultr work gateway, wazuh-1 and the estate check use machine identities
on the main Vultr account, made by
[`tofu/vultr-identities`](../../tofu/vultr-identities/README.md): one
service user per job, API only, least ACLs, keys placed straight into the
gateway's env files. They are made on prod-forge-gateway. The old host was
destroyed on 27 Oct 2026 (Deploy record #292). Samuel's owner key is for that
one apply only.

## Gate (from #199)

- `tofu/estate` output `gate = true`: no live server is unknown, hand or
  retire.
- Every live host and provider setting has a `tofu/` stack or an Ansible
  role here, and a deploy record.
- A nightly drift run (`tofu plan`, `ansible --check`) shows no change.

## What the estate check does today

It fails the plan when a server runs that no code names, and it lists the
rest by risk. It reads servers only (Linode and the main Vultr account).
It does not read Google Cloud, so the staff Keycloak box is not in this check.
Volumes, firewalls, buckets and the other vendors come next.
