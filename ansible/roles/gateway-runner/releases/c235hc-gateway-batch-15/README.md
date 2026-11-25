# DNS-only hooks repair — #1790

Source candidate only. A merge does not install this shelf or apply DNS.
A separate reviewed main pin, Deploy record and Samuel's go are required.

- Predecessor: batch-14, `0ac2e3f3744c724f54485303cb172e3024115d2b`.
- Successor: `54a72a1679aef69ed4cf319d8f9585992883366e`.
- Only changed shelf tool: `platform-reviewed-apply`.
- Resulting tool SHA-256:
  `11a93bf36be2a0c67198847bf480ee2de454cfaf1108b1e715171c4da7786812`.

The immutable patch applies to batch-13's helper, inherited unchanged by
batch-14. It excludes hooks mode from the c235hc support-activation argument
guard and lets the hooks run accept either of its already-validated shapes:
1 add / 0 change (DNS only), or 1 add / 1 change (DNS plus the exact webhook
rule). Empty first plans still refuse. Full plans, exact resource checks,
locks, floors, saved-plan apply and the empty second-plan gate stay intact.
No old release bytes, operator routes, Access design or tunnel source change.

## Remaining c0test boundary

The reported shared-state plan at `8d23289010a9ab27fa8e73812d41b24c313c0c4c`
is 1 add / 1 change: the hooks DNS record and the SSH Access support attachment.
That is not a DNS-only plan. This repair does not target a partial plan, ignore
Access changes or undo the intentional build-plus-support attachment in
`tofu/modules/gateway-edge/access.tf` (#1555). The host grant remains the SSH
gate (#1534); an expired legacy YAML support grant does not change that design.

c0test remains blocked pending an approved reconciliation of the Access drift
or a separately designed/reviewed DNS ownership path. Do not apply the reported
shared plan under DNS-only approval. A fresh live plan is still required for
c235hc after any separately approved helper installation.
