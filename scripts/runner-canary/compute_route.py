"""Read-only runner selection before requesting a grant or dispatching a job."""
import argparse
import json
import subprocess
import sys

REPO = "arcforgelabs/platform"
KEYS = ("PLATFORM_CI_RUNNER", "RUNNER_CANARY_GITHUB_BUDGET", "RUNNER_CANARY_FALLBACK")
# Compute eligibility does not establish identity, approve spending or release a writer.
ROUTES = {
    "qualify": ("github", "blacksmith", "boat"),
    "plan": ("github",),
    "reconcile": ("github",),
    "policy": ("github",),
    "verify": ("github",),
    "create": ("github",),
    "remove": ("github",),
}


def settings():
    values = {}
    for scope in ("organization-variables", "variables"):
        out = subprocess.run(
            ["gh", "api", "--hostname", "github.com", "--paginate", "--slurp",
             f"repos/{REPO}/actions/{scope}?per_page=100"],
            check=True, capture_output=True, timeout=10)
        pages = json.loads(out.stdout)
        rows = [r for page in pages for r in page["variables"]]
        if not pages or any(p["total_count"] != len(rows) for p in pages):
            raise ValueError("Incomplete routing settings")
        values.update({r["name"]: r["value"] for r in rows if r["name"] in KEYS})
    return values


def choose(operation, values, *, blocked=False):
    """A new selection only. Never take a run ID, token or existing grant."""
    # Actions compares configuration strings without regard to case.
    values = {k: v.lower() for k, v in values.items() if isinstance(v, str) and v.isascii()}
    eligible = ROUTES[operation]
    if values.get(KEYS[0]) == "blacksmith" and "blacksmith" in eligible:
        return "blacksmith"
    if not blocked and values.get(KEYS[1]) == "available":
        return "github"
    fallback = values.get(KEYS[2])
    if fallback in ("blacksmith", "boat") and fallback in eligible:
        return fallback
    raise ValueError("No approved compute")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=ROUTES)
    parser.add_argument("--github-blocked", action="store_true",
                        help="Exclude GitHub-hosted capacity immediately, even if the budget flag is stale")
    args = parser.parse_args()
    try:
        print(choose(args.operation, settings(), blocked=args.github_blocked))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        sys.exit("Held. No confirmed eligible runner. No job dispatched.")


if __name__ == "__main__":
    main()
