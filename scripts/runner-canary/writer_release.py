"""Credential-free dispatch check. Only reviewed source can add a release."""
from contextvars import ContextVar
import os
import sys
import re
import time


# No live issuer receipt has been qualified. Review each release on main.
# Entries bind the exact plan and a short UTC interval to a private Deploy.
ISSUER_QUALIFICATION = None
# Only pin a digest after independent qualification of the one-time installation.
DELEGATION_SHA256 = None
RELEASES = ()
# Host, branch and admitted database writer identity for removal only.
REMOVAL_DATABASE_SHA256 = None
# Pin only after independent verification of the retired creation and inventory.
REMOVAL_OBSERVATION_SHA256 = None
VERIFY_LOGINS = ()
PILOT = "a12170db-2a1a-414b-8b88-96a48d72b2c1"


# Scope the snapshot to the synchronous owner call. No ambient release is
# installed on other threads or left available to callbacks after return.
_active = ContextVar("pilot_snapshot", default=None)


def current(source, *, dispatch=None, api=None):
    binding = _active.get()
    if binding is None:
        return sys.modules[__name__]
    if not binding.open or binding.release.source != source:
        raise ValueError("Inactive release or source mismatch")
    if dispatch is not None and (binding.job is not dispatch or dispatch.source != source):
        raise ValueError("Dispatch mismatch")
    if api is not None and (binding.api is not api or binding.job is not None):
        raise ValueError("Unbound removal interface")
    return binding


def check(grant, digest, operation, compute, now, *, probe="", probe_end=""):
    return _check(grant, digest, operation, compute, now, probe, probe_end,
                  RELEASES, VERIFY_LOGINS, ISSUER_QUALIFICATION, DELEGATION_SHA256,
                  REMOVAL_DATABASE_SHA256, REMOVAL_OBSERVATION_SHA256)


def _check(grant, digest, operation, compute, now, probe, probe_end,
           releases, logins, qualification, delegation, database, observation):
    if (grant != PILOT or not re.fullmatch("[0-9a-f]{64}", digest)
            or operation not in ("create", "reconcile", "verify", "remove") or compute not in ("github", "blacksmith")):
        raise ValueError("Unexpected pilot request")
    if operation == "remove" and (compute != "github" or len(releases) != 1
            or not isinstance(observation, str)
            or not re.fullmatch("[0-9a-f]{64}", observation)
            or not isinstance(database, str)
            or not re.fullmatch("[0-9a-f]{64}", database)
            or not isinstance(delegation, str) or not re.fullmatch("[0-9a-f]{64}", delegation)):
        raise ValueError("Removal needs its own GitHub release and pinned delegation")
    if operation != "verify" and (probe != "" or probe_end != "" or logins):
        raise ValueError("An access check cannot authorize a box action")
    if any(r[2] == "verify" for r in releases):
        if (operation != "verify" or compute != "github" or len(releases) != 1
                or len(logins) != 2 or len(set(logins)) != 2 or probe not in logins
                or any(not re.fullmatch("[0-9a-f]{64}", value) for value in logins)
                or not isinstance(delegation, str) or not re.fullmatch("[0-9a-f]{64}", delegation)):
            raise ValueError("Verification needs a dedicated release and pinned delegation")
    matches = [r for r in releases if r[:4] == (grant, digest, operation, compute)]
    if len(matches) != 1:
        raise ValueError("Missing unique reviewed issuer release for this plan and runner")
    _, _, _, _, deploy, receipt, start, end = matches[0]
    if (type(deploy) is not int or deploy <= 0 or not re.fullmatch("[0-9a-f]{64}", receipt)
            or type(start) is not int or type(end) is not int
            or not start <= now < end <= start + 3600):
        raise ValueError("Invalid or expired issuer release")
    if operation == "verify" and (not re.fullmatch(r"[1-9][0-9]{0,9}", probe_end)
                                  or not now < int(probe_end) <= end):
        raise ValueError("Verification job deadline missing or expired")
    if receipt != qualification:
        raise ValueError("No matching independently verified issuer")
    return receipt


if __name__ == "__main__":
    try:
        if os.environ["OPERATION"] in ("create", "remove"):
            # The workflow invokes this file with -I. Import only the fixed
            # sibling reader from the pinned checkout in these two modes.
            from pathlib import Path
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from github_release import preflight, configure_job
            configure_job(os.environ)
            receipt = preflight(os.environ)
        else:
            receipt = check(os.environ["GRANT"], os.environ["PLAN_SHA256"], os.environ["OPERATION"],
                            os.environ["COMPUTE"], time.time(), probe=os.environ.get("PROBE_SHA256", ""),
                            probe_end=os.environ.get("PROBE_END", ""))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as output:
            print("issuer=" + receipt, file=output)
    except Exception:
        raise SystemExit("Writer release unconfirmed") from None
