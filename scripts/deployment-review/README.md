# Sydney deployment review

The first release is private and held. It serves only GET /ready. It cannot
approve an order. Staff remains active. The common Google administrator can
change both deployments and trust settings. Keep workload rights separate.

Build this directory from reviewed main with Podman. Save the exact image as
a docker archive, record SHA256 and compare the installed digest. Use
stage.ps1 with the dedicated temporary Google profile from #3001, the
reviewed commit, pinned crane 0.22.1, image archive and its recorded hash.
Inspect is the default. Install is create-only. Stop after any ambiguous
response and check the service, account ID and tag before further action.
Never repeat a create after a lost reply. Revoke the temporary profile.

The reader, browser and private owner have separate identities. Neither
workload gets grants at staging. Keep both services behind invoker IAM.
Verify the image digest, revision, identity and held response. On failure
keep Staff, isolate the failed revision, preserve records and remove only
the exact newly installed service after reconciling its identity and use.
Never disable shared APIs as a rollback shortcut.

## Activation prerequisites

Activation is a separate reviewed cut. Verify current group membership,
fixed Cloudflare audience and certificate, signed assertion and response,
the browser origin and the private service audience. Only the browser
service can be made publicly reachable. Derive the approver subject from the
verified primary account. Use the fixed group and user IDs and an isolated
reader with only directory membership read. Authorize short-lived reader
tokens only from the private owner. Never copy a service account key.

The owner needs its own regional Firestore database, a separately pinned
KMS signer, and the independently controlled observer public key. Register
the key before creation. Set the control record only after verifying the
generation, allowed operations, subject and signer. Withhold activation if
restore protection or the revocation feed is missing. The custodian must
write the subject denial before removing membership. The exact controller
and browser account IDs are mandatory. Neither runner invokes the owner.

The authenticated target controller posts job, binding, slot, summary and
requester to /orders after its own provenance, lease and plan checks.
The recipient opens /review/{binding}. The browser sends the signed
response to /saml/acs. Only POST /decision records a decision.
The controller sends binding and a new query to /consume once. Verify
the signature and exact job before committing the target start. Compare
the independently read start receipt before applying. Never retry an
uncertain response. Use /lookup with a new query. Keep the reservation
until /observe verifies an independent signed outcome. An abandoned
unspent request holds the target for manual reconciliation.

Run test_service.py with the pinned dependencies. It uses fake identity
and storage. It cannot qualify production. Require live cancellation,
separate confirmation on a repeat sign-in, withdrawal, concurrency,
restore and independent effect evidence before changing the Staff route.

## Signed login check

Use only a reviewed browser revision with no workload grants. Keep the
private owner held. Set ACTIVATION to login-check, CHECK_SUBJECT to the
independently verified issuer and primary email fingerprint, and CHECK_UNTIL
to an absolute Unix time at most 900 seconds ahead. Pin the Access audience
and public certificate separately. Never log a response, assertion or cookie.

Use one instance and one worker. A restart or instance change discards
outstanding requests. Visit /check at the exact browser origin and choose
the sign-in button. The callback spends the browser challenge before
verification, including on failure. Success proves only the signed identity
and group. It issues no session or approval and does not test live Directory
membership. No owner, journal or signer access is necessary.

Require a verified Access policy and coordinated sign-in before exposure.
Remove anonymous invocation immediately after the check, verify anonymous
denial, restore the pinned held revision and check authenticated readiness.
The time limit closes the handler, it does not remove IAM bindings.
