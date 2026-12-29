"""Cache public release metadata separately from loopback-only VM readers."""
import json
import re
import time
from pathlib import Path
from urllib.request import urlopen

with urlopen("https://registry.npmjs.org/openclaw/latest", timeout=10) as response:
    version = json.loads(response.read(1024 * 1024))["version"]
if not re.fullmatch(r"[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}", version):
    raise ValueError("Unexpected release")
path = Path("/run/arc-console-release/latest.json")
tmp = path.with_suffix(".tmp")
tmp.write_text(json.dumps({"version": version, "at": int(time.time() * 1000)}))
tmp.replace(path)
