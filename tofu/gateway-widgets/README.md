# Interim Gateway widgets

Platform #1164 repairs widget origins on hand-built Gateways.
Gandalf goes first. Wit needs a later window.
This stack creates only Gandalf's proxied sandbox CNAME.
It does not own the existing tunnel, chat record, Access application or customer data.
The rebuild remains #117.

Use [the cut runbook](../../docs/plans/gandalf-widgets-1164.md).
Install and verify ingress before DNS. Otherwise the widget name could reach chat.
Use reviewed merged source, a Deploy record and the admitted gateway commands.

## First setup

Add this stack's state bucket through tofu/bootstrap.
Require exactly one bucket addition and no other change.
Use platform-tofu new-state-key tofu/gateway-widgets for its encrypted passphrase.
Merge that encrypted file before the gateway role installs it.
The existing state-passphrase register group covers it.

Mint two 90-day tokens through the existing attended mint route.
Keep them on prod-forge-gateway with its verified egress limits.
Use --fields cf,s3 and only this stack's bucket and zone.
The new register rows remain planned until the mint records made and expires.

| File | Rights |
| --- | --- |
| plan/gateway-widgets.env | DNS Read, Zone Read on arcforge.au; object read on arcforge-platform-tfstate-gateway-widgets |
| apply/gateway-widgets.env | DNS Write, Zone Read on arcforge.au; object write on the same bucket |

Do not reuse another stack's state keys or broaden its zone grant.
The bootstrap apply token stays short-lived under its existing procedure.

## Offline proof

Use the pinned OpenTofu 1.13.1 and Cloudflare 5.27.0.

    tofu init -backend=false -input=false -lockfile=readonly
    tofu validate
    tofu test

The mock proves the DNS request, not provider acceptance.
The real connector parser proves route selection.
The live Deploy must prove connected rules, chat Access and the rendered widget.

## Retirement

Keep this state until the replacement passes the #117 rebuild gate.
A later approved cut removes the named record and retires its two tokens.
This repair deletes no state bucket or customer data.
