"""Credential-free dispatch check. Only reviewed source can add a release."""
import os
import re
import time


# No live issuer receipt has been qualified. Review each release on main.
# Entries bind the exact plan and a short UTC interval to a private Deploy.
ISSUER_QUALIFICATION = None
# Only pin a digest after independent qualification of the one-time installation.
DELEGATION_SHA256 = None
RELEASES = ()
PILOT = "a12170db-2a1a-414b-8b88-96a48d72b2c1"


def check(grant, digest, operation, compute, now):
    if (grant != PILOT or not re.fullmatch("[0-9a-f]{64}", digest)
            or operation not in ("create", "reconcile") or compute not in ("github", "blacksmith")):
        raise ValueError("Unexpected pilot request")
    matches = [r for r in RELEASES if r[:4] == (grant, digest, operation, compute)]
    if len(matches) != 1:
        raise ValueError("Missing unique reviewed issuer release for this plan and runner")
    _, _, _, _, deploy, receipt, start, end = matches[0]
    if (type(deploy) is not int or deploy <= 0 or not re.fullmatch("[0-9a-f]{64}", receipt)
            or type(start) is not int or type(end) is not int
            or not start <= now < end <= start + 3600):
        raise ValueError("Invalid or expired issuer release")
    if receipt != ISSUER_QUALIFICATION:
        raise ValueError("No matching independently verified issuer")
    return receipt


if __name__ == "__main__":
    try:
        receipt = check(os.environ["GRANT"], os.environ["PLAN_SHA256"], os.environ["OPERATION"],
              os.environ["COMPUTE"], time.time())
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as output:
            print("issuer=" + receipt, file=output)
    except ValueError as error:
        raise SystemExit(str(error)) from None
