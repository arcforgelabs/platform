# Staging island on Boat

Status: building. Samuel chose "Boat island, then canary" on 27 November 2026,
04:00 UTC. Design page: https://claude.ai/artifact/B45aepL7ZVpDVQMxsNu6As

## Goal

Each change gets a fresh box before it goes to customers:

1. The island tests the change on a fresh box. The box comes from the same
   order path and the same Ansible role as a customer box. Samuel can sign in
   and try it. Then the island deletes everything.
2. Each deploy then makes one canary box through the live order path, and
   deletes it after the checks pass.
3. When the first island run passes, the standing test box `c0test` is
   deleted (about US$24 a month).

## Rules

- **No link to production.** The island has its own gateway, sign-in realm,
  secret store and test zone. No production key goes to the island. Only
  reviewed code on main crosses.
- **Test data only.** Boat runs in the EU. The island holds no customer data.
- **No new spend.** The island uses the US$20 Boat plan that we pay now
  (US$20 of machine time a month). `island/island.yaml` sets a cap of US$15 a
  month and 20 starts a day. The driver refuses a start that could pass a cap,
  so Boat never takes a wallet charge.
- **Always delete.** Each sandbox has a Boat stop time (`ttlSeconds`) as a
  fail-safe. The driver deletes each sandbox in a `finally` step, then lists
  Boat to show that it is gone. `sweep` deletes any island sandbox that no run
  holds.
- **The Boat key stays on the gateway.** It is in the root-only slot
  `boat-console/api-key` (#1645). A sandbox is made with `noEnv`, so it gets
  no account environment.

## Parts

```text
prod-forge-gateway (holds only the Boat key)
  └─ platform-island <step> <journal> <main commit>
       └─ scripts/island/island (from that commit)
            └─ Boat API: island-<run>-<part> sandboxes
                 ├─ gateway    staging gateway, sign-in realm, secret store, console in Stripe test mode
                 └─ box        a fresh box: Ubuntu 26.04 KVM guest, the openclaw-gateway role
```

## Finding: Boat gives Ubuntu 24.04, a box needs 26.04

A customer box runs Ubuntu 26.04 (`resolute`). The role refuses 24.04 for a
standard box (`tasks/identity.yml`). Boat sandboxes run Ubuntu 24.04 and have
`/dev/kvm` (docs.boat.dev). So the island box is a KVM guest from the Ubuntu
26.04 cloud image, inside a Boat sandbox. The role then runs over SSH, as it
does for a customer. The probe (step 1) proves `/dev/kvm` before step 2 is
built on it.

## Steps

| Step | What | State |
|---|---|---|
| 1 | Driver: `check`, `plan`, `probe`, `sweep`, `show`; gateway command `platform-island`; Arc wires `1645 island-*`; key slot `boat` | This PR |
| 1a | Arc places the Boat key and runs one probe (one YubiKey sitting) | After merge and a tools run |
| 2 | Box build: a `default` sandbox (4 cores, 8 GB) runs a 2-core, 4 GB Ubuntu 26.04 guest; the role runs on it; Samuel gets one token-gated Boat link | Next |
| 3 | Island sign-in and order: island Keycloak realm with Samuel's staging account; the console in Stripe test mode; the order runner with an island mode (see below) | After step 2 |
| 4 | Test zone: Cloudflare tunnel, Access and R2 on a separate test zone, so the box's edge is tested too | Needs a domain (new spend: a decision card first) |
| 5 | Canary: one box through the live order path in each deploy, deleted after | After step 3 |
| 6 | Delete `c0test` after the first island run passes | After step 5 |

## What the order runner does differently on the island

| Stage | Production | Island |
|---|---|---|
| 3 | Merges `customers/<account>.yaml` into main | Keeps the rendered file on the island gateway; nothing goes to main |
| 4 | `tofu/customers` makes a Linode host | Asks Boat for the box sandbox (the canary tests the Linode step) |
| 5 | `tofu/console` box list | The island console's box list |
| 6 | Keycloak groups in realm `arcforge` | The island realm |
| 7, 8 | Backup key, Grafana token | Skipped until step 4; the role's backups and tunnel tags are left out |

## Cost

| Item | Each run | A month at 30 runs |
|---|---|---|
| Probe (small, at most 15 minutes) | US$0.0045 at most | Once |
| Box (default sandbox, about 2 hours) | about US$0.07 | about US$2.20 |
| Gateway (large sandbox, about 2 hours) | about US$0.15 | about US$4.30 |

All of it is inside the US$20 of machine time that the Boat plan includes.

## Way back

Run `platform-island sweep`, then take the `boat` key out with
`replace-key` or revoke it in Boat. Remove the `platform-island` entry from
`platform_mint_scripts` and the `1645 island-*` wires.
