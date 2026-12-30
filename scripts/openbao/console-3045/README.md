# Console #3045 attended approval preparation

The Staff stack defines a disabled client. Leave
`console_3045_approval_enabled` false until the full release owner is
installed and verified. The fixed `--console-3045-only` ceremony is separate
from normal Staff setup. It requires the reviewed main commit, Samuel's
attended workstation and the existing private OpenBao recovery procedure.
It refuses any existing mount or policy. Reconcile partial setup before
continuing. Verify the client, isolated role, pins and session retirement.
This change does not provide a Worker apply command. The [release record](../../../docs/deploy-drafts/console-3045/record.md)
defines the sole permitted payload. Keep gateway maintenance separate.

## Scope

The dedicated client requires the existing hardware browser flow. OpenBao
must validate its audience, issuer, signature, client, action and release.
Use the reviewed Staff signing pins and ES256 only, with no default role.
The private owner checks Samuel's enrolled subject against both the signed
holder and the authenticated subject. Its only token policy is self-revocation.
Do not install the templates as part of general Staff configuration.

The signed identity proves the user and release. The gateway binds the
specific plan to that sign-in. Before displaying the complete Staff link,
the exclusive owner must durably associate the device challenge digest with
the scope, current boot, session and deadline. Show the full scope and plan
fingerprints, operation, target, reviewed summary and expiry on the trusted
terminal. Never log a device code, approval URL, token or plan.

## Required activation review

A separate change must provide an installed private owner and native admission
for the fixed argument list in attended.py. The owner supplies the trusted
staff-login module. Do not import code from the release bundle or accept
caller-selected callbacks. No installed owner or privileged entry point is
provided here. Verify these requirements before enabling the client.

- Hold the publication, Console and order-runner locks. Check the fresh
  queue, unused confirmation, installed tools, exact archive, recovery
  version, live baseline, secret versions, four registrations and migrations.
- Generate a fresh sealed saved plan. Require independent authenticated review
  of its exact bytes, a single Worker change, known assets and no other effect.
  Keep the diagnostic plans ineligible.
- Use platform-role-direct Console3045Approval under the private owner locks. In one
  transaction revalidate the challenge, review, identity, engine, state,
  scope, generation, session and both clocks. Refuse prior use of any proof,
  request, plan or confirmation. Fence other writers and durably record one
  start before the writer can run. Keep that fence through crashes and expiry.
- Recheck the guard inside the writer. Apply only the reviewed bytes once.
  Record the exit, require all attended postchecks and a clean follow-up plan,
  retire temporary access and verify cleanup before closing. Reconcile any
  ambiguous result under the original journal. Never retry the approval.
- Review the isolated mount, policy, enrolled holder and disabled client
  independently. Verify exact readback and hold activation on any mismatch.
  Remove this one-release integration after verified closure.

Run the isolated tests with `python3 -I -B scripts/openbao/console-3045/test_attended.py`.
The fixture owner exercises the contract only. It provides no production evidence.
