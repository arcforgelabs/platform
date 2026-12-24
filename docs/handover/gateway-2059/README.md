# Gateway 3 operator handoff and recovery drafts

Start here for #2059. This is a 24 December 2026 source snapshot against 25660c42. The writer was off, with zero of two live proofs. No recovery host or pilot had been purchased. No production worker jobs had been installed. Treat live state as unknown until freshly verified. Nothing here grants access, authorizes spending or schedules a deployment.

## Take over the role

Read [repository instructions](../../../AGENTS.md), [gateway access](../../gateway-access.md), [operator routes](../../gateway-operator-route.md), [release rules](../../releasing.md) and [tracking](../../tracking.md). Use the current workstation's installed access and approval skills. Confirm the authorized operator and exclusive handback. If the other operator is unavailable, reconcile open jobs with the owner before any prompt.

Gateway 3 owns scheduling, release diffs, independent review coordination, attended preview and installation, verification, withdrawal and proof of denied re-entry. Gateway 1 owns the controller, provider integration and recovery writer. Coordinate exact source pins and one operator at a time. Keep the workstation hardware touch separate from Staff approval. Use the permitted private channel for fresh human approvals. Never reuse a prior link, journal or attendance reply. Report only sanitized results and verified closure.

Last reported full role was #2588 and tools were #2673. Recheck the live full role, tools, sync, shelf, journal and register separately. Include #2663 register changes and reminder timer behavior in the next full-role review. Prior file setup access was removed and denial verified. Do not replay that setup. Existing private network routes still need endpoint proof.

## Continue offline

1. Read [recovery design](../../../tofu/writer-restore/README.md), its adjacent stage guides, [OpenBao](../../../scripts/openbao/recovery2059/README.md) and [pilot](../../../scripts/runner-canary/README.md). Merged work includes #2686 isolated dependencies, #2687 planner binding, #2689 sign-out verification and #2690 stable shutdown evidence across mounts. Keep the merged planner checks.
2. Review the [role and inverse](role/supervisor/README.md) and [entry pair](role/entry_pair.py.in.txt). The [controller drafts](controller/) cover pickup, locking, activation history, original file identities, provider evidence and withdrawal. Follow supervisor_wait, supervisor_journal, supervisor_prepare, supervisor_stage, supervisor_dispatch, provider_evidence and withdrawal_proof in that order. The two diff files are review references only. Reconcile their changes with the latest native helper and policy tests. Do not apply them directly.
3. Resolve mount visibility and issuer custody. The proposed PrivateMounts setting needs review. Verify the actual running process, namespaces, address families and absence of inherited external sockets before staging. Preserve the host check. Use a filesystem watcher channel after identity drop. The draft stage_service imports accounts directly from stage_unit. Review and reseal both copies. Use the separately pinned private dependencies from the merged source.
4. Supply the authenticated watcher and issuer, dispatcher clearance and independent proof of provider retirement or non-issuance. Verify normal completion, unused permission, waiting abort and interrupted operations separately. Keep the independent 20-minute deadline. Readiness only means waiting. Check both release commits, sole parent, trees, payloads, CI and withdrawal path before enable. Preserve exclusion through verified removal. Stop on ambiguous history.
5. Complete filtered five-voter sign-out evidence and temporary access retirement. Finish real Google issuer and delegation bindings, refresh images and qualify five jobs. Review a fresh purchase plan separately with the owner. Prove two distinct approved runs independent of the gateway, one pilot creation and separate removal of that exact pilot. Retain private evidence of identity, absence, access retirement and duplicate prevention.

## Reproduce the offline checks

All draft sources are inert text outside runtime paths. REVIEW_OPERATOR, REVIEW_GATEWAY, REVIEW_HOST_ADDRESS, UNBOUND and unset pins are deliberate. Test-only fixture hashes are synthetic or derived from this sanitized copy. No deployment manifest, private receipt, account inventory, key material or workstation configuration is included. Recover current bindings only through the approved process. Never promote a fixture.

Use a disposable Linux test environment with Python 3.14 and PyYAML, no credentials and no live services. Run as root inside that disposable environment with UID and GID 722 mapped for the observer fixture. From the repository root, run the following in Bash. Check for skips. These tests do not exercise native admission, production isolation or provider access.

```bash
set -eu
P=docs/handover/gateway-2059
T=$(mktemp -d)
for f in "$P"/role/*.txt "$P"/role/supervisor/*.txt "$P"/controller/*.txt; do
  cp "$f" "$T/$(basename "$f" .txt)"
done
export PYTHONPATH="$T:$PWD/tofu/writer-restore"
V=$PWD/ansible/roles/gateway-runner/files/platform-approved-source
cd "$T"
for f in test*.py; do
  case "$f" in
    test-entry-records.py)
      python3 -B "$f" entry_pair.py.in entry
      python3 -B "$f" entry_pair.py.in private
      python3 -B "$f" entry_pair.py.in partial
      python3 -B "$f" entry_pair.py.in normal ;;
    test-ready.py) python3 -B "$f" installer.py.in ;;
    test-prepare.py|test-supervisor-stage.py) python3 -B "$f" entry_pair.py.in ;;
    test-journal.py) python3 -B "$f" "$V" ;;
    *) python3 -B "$f" ;;
  esac
done
```

The source snapshot excludes live launchers, machine paths, logs, generated inventories and signed approvals. A successor can continue engineering from this directory and the merged repository. Actual execution requires current owner authorization, independent review and the admitted deployment route.
