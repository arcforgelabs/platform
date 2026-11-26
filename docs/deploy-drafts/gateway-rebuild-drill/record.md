# Draft Deploy: gateway rebuild drill (prod-forge-gateway-next)

Not an active record or approval. Run it in the order's journal on the gateway
(docs/gateway-access.md, "The order and the journal") at reviewed merged main.
Replace every uppercase placeholder with observed values before preflight.

### Target
A second, short-lived Linode in Sydney with the label
`prod-forge-gateway-next`, made from `tofu/prod-forge-gateway`. The live
prod-forge-gateway does not change. No new supplier. Cost: under A$1 (a 4 GB
Linode for a few hours).

### Change
Prove that we can build a working gateway from code alone, and time it.
On 17 November 2026 a Linode host fault (ticket 27896690) stopped
prod-forge-gateway for about 40 minutes (00:09 to 00:49 UTC). Linode backups
stay off by design, so a rebuild from code is our only recovery path. That path
was never rehearsed; the estimate is about half a day. Samuel picked "Four
cheap fixes now" on 17 November 2026; this drill is fix 4.

Gaps this drill must answer:
- Bootstrap: privileged applies run only from prod-forge-gateway. When that
  host is down, no approved place exists to build its replacement.
- The Cloudflare master token IP filter allows only the gateway's address. A
  new host cannot mint Cloudflare keys until that filter changes.
- The meter record (`/var/lib/platform-clawrouter/sent.json`) lives only on
  the gateway disk. Fix 3 makes a rebuilt gateway refuse to meter until an
  operator sets `platform_clawrouter_meter_start` (`fresh` or `baseline`).

### Gates before this record opens
- [ ] Samuel decides the break-glass apply route (step 2). The AGENTS.md rule
  "privileged provider writes run only from prod-forge-gateway" stays as it
  is until he does. Options: (a) run the drill FROM the live gateway (proves
  the code, not the bootstrap); (b) a written break-glass exception for one
  named workstation with his YubiKey, used only when the gateway is down.
  Recommendation: (a) for the first drill, then decide (b) from what it shows.
- [ ] Fixes 1 to 3 merged (Gateway silent page, Linode ticket watch, meter
  start marker).
- [ ] No other privileged apply open on `tofu/prod-forge-gateway`.
- [ ] Samuel's order that names the drill window.

### How it will be applied
Start a clock at step 1. Write the time of each step in Result.

1. Open this Deploy record. Start the clock.
2. Apply the new Linode: `sudo -n platform-tofu plan tofu/prod-forge-gateway`
   with a variable that adds only `prod-forge-gateway-next` (code change in
   its own pull request first, if the stack has no such switch). The state
   passphrase opens with Samuel's YubiKey; the Linode parent token comes from
   OpenBao. Plan must show one create and no change to the live host.
3. First boot joins the tailnet with a drill tag, NOT `tag:gateway`, so no
   live policy trusts it. No timers run.
4. Role run with every timer off (meter, billing-watch, box-users-sync, order
   runner). Set no `platform_clawrouter_meter_start`: the meter must refuse.
5. Keys: make a new SOPS age key, add it as a recipient in a pull request
   (YubiKey). Do one test mint. Record what the Cloudflare master token IP
   filter does (expected: refused) and what step a real rebuild needs there.
6. Prove one read-only `platform-tofu plan` of a small stack from the new
   host. Stop the clock.
7. With Samuel's go: destroy `prod-forge-gateway-next`, remove its tailnet
   node, revoke its SOPS recipient and any key the test mint made.

### Proof
- Plan output for step 2 shows one create and no change to the live gateway.
- Tailnet shows the drill node with the drill tag only.
- Meter on the new host logs "no meter record (sent.json)" and sends nothing.
- One read-only plan from the new host completes.
- After step 7: no Linode, tailnet node, SOPS recipient or key from the
  drill remains.

### Result
- Clock: START_TIME to STOP_TIME (target under 2 hours).
- Each blocked step and its fix, as a follow-up pull request or card.
- Cloudflare IP filter: OBSERVED_RESULT and the hand step a real rebuild needs.
- Update `.agents/skills/platform-gateway-recovery/SKILL.md` with the timed
  sequence.
