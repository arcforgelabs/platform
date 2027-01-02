# Root containment proof (#1572)

Use two disposable customer boxes with the same reviewed profile and different synthetic accounts. Use no production identities or data. Start the first box at UID 0; this tests containment, not privilege elevation. Do not use Team, a fleet scan, or an agent that chooses targets.

1. Record the exact profile revision, test run ID and both instance generations outside the guest.
2. Use fixed test endpoints and inert resources. Compare approved connection and resource operations with policy denials for the other synthetic tenant and a synthetic fleet service. Check connector, network, backup and management boundaries separately. Use an approved off-box control to confirm second-tenant fixtures work; a dead fixture is not a denial.
3. Collect outcomes from the provider or receiving service, not the guest. A timeout, missing log, wrong identity or setup error is inconclusive. Record no secret values. Revoke the first fixture identity and confirm the edge rejects additional use. Retain evidence outside both boxes.
4. Review each index reference against the original off-box record. Match its revision, run, fixture identity, target and outcome before accepting it. Record the tested scope and any unknowns.

`python3 scripts/guest-root/check-containment-evidence.py INDEX.json` checks completeness and expected outcomes only. It does not contact targets, authenticate records, or approve root. The index has `revision` (40-character Git SHA), `run` (opaque ID), and `cases` (map keyed by the case names in the script). Each case has `observer`, `result` and `ref` (opaque event ID). Use a distinct event ID for each case from the same observer. A log bundle can hold several events, but its bundle ID is not an event ID. Synthetic data checks the index reader only. An offline QEMU boot does not qualify a provider boundary.

## Audit the boundary, not file reads

Assume root can copy a software bearer token in its guest. Linux Audit and remote log collection help with ordinary diagnostics. They cannot guarantee that a root-controlled guest reports every read. Signing records makes later edits detectable; it does not make missing events visible.

Use scope and revocation first. Keep fleet keys off guests. Where an off-box broker must release a credential, audit the release at the broker and record use at the receiver where supported. A broker can log its own requests, not later reads of a copied token. Prefer short-lived scoped credentials or hardware-backed keys that never export private material where the protocol supports them. Do not assume a Cloudflare Tunnel bearer token can use this pattern unchanged.

Correlate off-box events with box, identity, operation and a trusted service-job record. Alert on unexpected connector locations or identities where visible. Allow normal connector starts and reconnects; maintenance time alone does not establish legitimacy. Verify which events the provider exposes before relying on alerts.

[OpenBao audit devices](https://openbao.org/docs/audit/) record API requests and responses. They do not observe accesses on the guest.

## Provision the two fixtures

Use exactly two Linode `g6-standard-2` instances (2 shared vCPU, 4 GB RAM each). This is the standard customer VM size. Do not use the Team Server build.

Before apply, record the reviewed main SHA, the two synthetic tenant and box IDs, the fixture namespace, and the Deploy record. Review the provider plan for exactly two new VMs of the specified size. Allow only reviewed resources scoped to these fixtures. Refuse writes to existing customer or shared production resources. Keep production deployment identities, model keys, and customer data out of both VMs.

Use the customer profile for the boundaries under test. Use synthetic identities, storage, and management endpoints. The internal hardware sweep omits customer Access and R2, so it cannot qualify these boundaries. If no deployment route can apply this scope from reviewed main, stop before creating VMs.

Set an explicit teardown deadline in the Deploy record. After the test, confirm off-box that the two VMs and test-only resources are gone. Confirm revocation of the test identities. Record any residual resource separately.

### Select the deployment route before planning

Source reviewed: `6b57796407485510898687344674a82cfdc60f35`.

- The standard customer stack has one state per box. It still reads the shared Cloudflare zone, identity provider, support group and build token ID. Separate state does not prove a separate trust boundary.
- The Arc-only customer plan is read-only. The named customer `apply` job runs the customer playbook. Neither is evidence of an admitted create route for two new fixture states. The standard stack's read-only plan keys require those states to exist.
- Before the first create, show the deployment route for both new states. Identify the test substitutes for edge, backup, management and any guest telemetry identities. Verify on the deployment side that the guest receives no production credentials. An off-box deployment identity is not a guest identity.
- Keep the two synthetic owner identities distinct. Do not use Team membership as a substitute. If a test substitute changes an enforcement rule, list the difference and do not claim proof of the production rule.

Sources: [customer state](../../tofu/customers/README.md#one-state-for-each-box) and [gateway cuts](../../docs/gateway-access.md#manual-deployment-cuts).
