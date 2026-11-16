# Runbook: maintain the Bitwarden domain claim

Bitwarden organisation **Arc Forge Labs** owns the claim for `arcforge.au`.
Samuel's web console showed **Claimed** at 09:32:19 on 29 October 2026
(Australia/Adelaide).

VentraIP manages the domain registration. Cloudflare serves its domain records.
The authoritative name servers are `burt.ns.cloudflare.com` and
`hazel.ns.cloudflare.com`.

```mermaid
flowchart LR
  V["VentraIP: domain registration"] -->|delegates to| C["Cloudflare: public text record"]
  C -->|verifies ownership for| B["Bitwarden: arcforge.au claimed"]
```

## Verification record

Keep this public text record while the domain is claimed. Bitwarden checks it
continuously. Its value is public domain ownership proof, not a credential.

```json
{
  "type": "TXT",
  "name": "arcforge.au",
  "content": "bw=TiXu0YsjX9y83hiUYto0WgGtKRicJGKoGZIKlhaPPQ5o",
  "ttl": 300
}
```

Cloudflare zone identifier: `1af9a25123ee826ec7cada8aa2016376`.
Record identifier: `871dc987ab6cd20068eca5574bd9bc97`.

The record was added from `prod-forge-gateway` under
[Deploy #440](https://github.com/arcforgelabs/platform/issues/440).
The temporary token had DNS Write and Zone Read for this zone only.
It was revoked after the record was read back. Its gateway file was removed.
No other domain record changed.

## Check or restore

Check the public answer:

```sh
dig @burt.ns.cloudflare.com +short TXT arcforge.au
dig @hazel.ns.cloudflare.com +short TXT arcforge.au
dig @1.1.1.1 +short TXT arcforge.au
dig @8.8.8.8 +short TXT arcforge.au
```

All four returned the exact verification value after the change.
If the record is missing, restore the record above through the approved
Cloudflare write path on `prod-forge-gateway`. Then open **Settings > Claimed
domains** in the Bitwarden Admin Console and verify the domain.

Domain records are not yet managed by an OpenTofu stack. This document records
the manual record until [the domain record import](https://github.com/arcforgelabs/platform/issues/20).
The documentation does not apply or monitor the record.

To undo the claim, remove the domain claim in Bitwarden first. Confirm the
record identifier and value before removing only this record from Cloudflare.

Source: [Bitwarden claimed domains](https://bitwarden.com/help/claimed-domains/).
