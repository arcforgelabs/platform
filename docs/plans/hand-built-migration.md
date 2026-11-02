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

## Order (highest risk first)

| # | Deployment | Vendor | Today | Path | Owner | Waits on |
|---|---|---|---|---|---|---|
| 1 | prod-forge-work | Vultr | `tofu/work-gateway` scaffold exists; not applied. The live host is still hand-built | Rebuild from `tofu/work-gateway` with `svc-work-gateway` and the `openclaw-gateway` role, then delete the hand build (arcforgelabs/platform#176) | This plan | Samuel's go and a Deploy record; state and join credentials; OpenBao for runtime secrets; internal role entry point; dedicated tailnet tag after arcforgelabs/platform#452 |
| 1 | prod-forge-gateway (Linode 95292482) | Linode | **Done 27 Oct 2026**: deleted under Deploy record #292; the host built from code now has the name | **First (Samuel, 26 Oct 2026).** `tofu/prod-forge-gateway` builds `prod-forge-gateway-next`; the gateway-runner role sets it up, with operator sudo rules in code. Every key made new, nothing copied. LiteLLM retires (infrastructure#441); Caddy, customer WireGuard edge and alert receiver retire. Then delete the old host (closes security#10). Steps: tofu/prod-forge-gateway/README.md | This plan (#150) | Samuel's go for the old host delete |
| 2 | prod-monitoring | Linode | Scripts; SSH open to the internet (infrastructure#306) | Delete. Grafana Cloud takes its alerts (#155); the RustDesk relay moves to its own box in code, or retires | #155 | Grafana Cloud alerts live; a home for the RustDesk relay |
| 3 | prod-horizon, prod-embark | Linode | By hand; customer data | New `customers/<client id>.yaml` each, start from zero (#117). The new box is `prod-gw-<client id>-01` (#514), so its label never clashes with the old box; delete the old box after the new one passes its restore test (#486) | #117 | First customer file; OpenBao |
| 4 | prod-forge-postgres | Linode | By hand; no known purpose | Delete and shred (rule 2) | Thread "Secure Linode sign-in with staff Keycloak" | Samuel's go (card in that thread) |
| 4 | Recovery drill box | Linode | Exists? (infrastructure#302) | If the estate plan finds it: delete and shred (rule 2) | This plan | Estate plan |
| 4 | Old hub backups | Backblaze B2 | No code | Delete and shred (rule 2; no Backblaze) | Map section 04 | Samuel's go |
| 5 | prod-golden | Linode | By hand reference build | Delete (rule 2). The customer-gateway module is the reference now | #117 | Samuel's go |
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
gateway's env files. They are made on prod-forge-gateway-next at step 5 of its
swap, with Samuel's owner key for that one apply only.

## Gate (from #199)

- `tofu/estate` output `gate = true`: no live server is unknown, hand or
  retire.
- Every live host and provider setting has a `tofu/` stack or an Ansible
  role here, and a deploy record.
- A nightly drift run (`tofu plan`, `ansible --check`) shows no change.

## What the estate check does today

It fails the plan when a server runs that no code names, and it lists the
rest by risk. It reads servers only (Linode and the main Vultr account).
Volumes, firewalls, buckets and the other vendors come next.
