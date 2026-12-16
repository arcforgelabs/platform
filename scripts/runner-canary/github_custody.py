"""OpenBao owner renders exact-run policies. The publisher cannot administer roles."""

from github_plan import RUN_ID, Refused


def paths(run):
    if not isinstance(run, str) or not RUN_ID.fullmatch(run):
        raise Refused("expected a numeric GitHub run")
    return (f"runner-canary/data/github-admissions/{run}", f"runner-canary/data/github-writes/create/{run}")


def policies(run):
    """Install separately, with short-lived logins for different operators."""
    admission, custody = paths(run)
    verifier = f'path "{admission}" {{ capabilities = ["create"] }}\n'
    publisher = (
        f'path "{admission}" {{ capabilities = ["read"] }}\n'
        f'path "{custody}" {{ capabilities = ["create"] }}\n'
    )
    return verifier, publisher


def create_once(api, token, path, data):
    result = api("POST", path, token, {"options": {"cas": 0}, "data": data})
    if result["data"]["version"] != 1:
        raise Refused("uncertain first version, stop and reconcile")


def verified_admission(api, token, run, expected):
    record = api("GET", paths(run)[0], token)["data"]
    if record["metadata"]["version"] != 1 or record["data"] != expected:
        raise Refused("independent admission receipt differs")
