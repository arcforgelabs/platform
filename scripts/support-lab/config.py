"""Build a private, local-only profile. No destination URLs come from the environment."""
import json
from pathlib import Path
import sys

state = Path(sys.argv[1])
seed = (state / "seed.log").read_text().splitlines()
profile = json.loads(next(line[11:] for line in seed if line.startswith("LAB_CONFIG=")))
profile["postgres"] = (state / "accounts.env").read_text().splitlines()[0].split("=", 1)[1]
staff = profile.pop("staff")
assert len(staff) == 2 and len({a["id"] for a in staff}) == 2
assert all(profile.values())
(state / "staff.json").write_text(json.dumps(dict(account=profile["accountId"], inbox=profile["inboxId"], staff=staff)))
(state / "client.json").write_text(json.dumps(profile))
