"""Publish only the reviewed Console bundle. Never retry an uncertain write."""
import json
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.request import Request, urlopen

WORKER = "arcforge-console"
SITE = "https://platform.arcforge.au/"
UUID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def api(path, data=None):
    account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    token = os.environ["CLOUDFLARE_API_TOKEN"]
    require(re.fullmatch("[0-9a-f]{32}", account) and token, "Missing Console settings")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/workers/scripts/{WORKER}/{path}"
    request = Request(url, None if data is None else json.dumps(data).encode(),
                      {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        body = json.load(response)
    require(body.get("success"), "Cloudflare refused the operation")
    return body["result"]


def current():
    deployment = api("deployments")["deployments"][0]
    versions = deployment["versions"]
    require(len(versions) == 1 and versions[0]["percentage"] == 100, "Traffic is split")
    version = versions[0]["version_id"]
    require(re.fullmatch(UUID, version), "Invalid active version")
    return version, deployment["id"]


def bindings(version):
    result = api("versions/" + version)
    require(result["id"] == version, "Unexpected version")
    rows = result["resources"]["bindings"]
    by_name = {b["name"]: b for b in rows}
    require(len(rows) == len(by_name), "Duplicate binding")
    for name, kind in {"ASSETS": "assets", "CHECKOUT_DB": "d1", "CLAWS": "kv_namespace",
                       "ACCESS_TEAM_DOMAIN": "plain_text", "ACCESS_AUD": "plain_text"}.items():
        require(by_name.get(name, {}).get("type") == kind, "Missing required connection")
    del by_name["ASSETS"]
    return by_name


def upload(root, old, connections):
    # Wrangler retains secrets on version uploads. --keep-vars preserves
    # ordinary variables. Do not also declare these as inherited resources.
    latest = api("versions")["items"][0]
    require(latest["id"] == old, "Latest upload differs from live. Check version history")
    retained = {"secret_text", "secret_key", "plain_text", "json"}
    resources = [name for name, row in connections.items() if row["type"] not in retained]
    config = {
        "name": WORKER, "main": "dist-worker/index.js", "no_bundle": True,
        "compatibility_date": "2026-10-01", "compatibility_flags": ["nodejs_compat"],
        "assets": {"directory": "./dist", "binding": "ASSETS",
                   "run_worker_first": ["/*"], "not_found_handling": "single-page-application"},
        "unsafe": {"bindings": [{"name": name, "type": "inherit", "version_id": "latest"}
                                for name in sorted(resources)]},
    }
    (root / "wrangler.json").write_text(json.dumps(config))
    report = root / "upload.jsonl"
    command = Path("ui/node_modules/.bin/wrangler").resolve()
    run = subprocess.run([command, "versions", "upload", "--keep-vars", "--config", "wrangler.json",
                          "--message", os.environ["RELEASE_SHA"]], cwd=root,
                         env={**os.environ, "WRANGLER_OUTPUT_FILE_PATH": str(report)},
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
    if run.returncode:
        # Report only known stages and numeric error codes in public logs.
        for stage in ("/workers/services/", "/assets-upload-session", "/workers/assets/upload",
                      "/versions", "/subdomain", "Building list of assets", "Uploading", "Uploaded", "Authentication error",
                      "permission", "validation", "inherit", "not authorized", "not found"):
            if stage.lower() in run.stdout.lower():
                print("Wrangler diagnostic:", stage)
        print("Wrangler exit", run.returncode, "codes", re.findall(r"code: (\d+)", run.stdout))
    require(run.returncode == 0, "Upload failed. Check version history before retrying")
    entries = [json.loads(line) for line in report.read_text().splitlines() if line.strip()]
    item, = [e for e in entries if e["type"] == "version-upload"]
    version = item["version_id"]
    require(item["worker_name"] == WORKER and re.fullmatch(UUID, version)
            and version != old, "Unexpected upload result")
    return version


def promote(version, expected):
    require(current() == expected, "Deployment changed. Stop and reconcile")
    try:
        api("deployments", {"strategy": "percentage",
                            "versions": [{"version_id": version, "percentage": 100}]})
    except (OSError, ValueError):
        print("No clear reply. Checking live traffic without retrying the write")

    for _ in range(8):
        active = current()
        if active[0] == version:
            return active
        require(active == expected, "Conflicting deployment")
        time.sleep(3)
    raise SystemExit("Unclear deployment result. Check live traffic before any retry")


def public_file(path):
    url = SITE + path
    with urlopen(Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "ArcForge-Console-Release/1.0"}), timeout=12) as response:
        if response.status != 200 or response.url != url:
            raise ValueError("Unexpected response")
        return response.read(10_000_000)


def entry(html):
    match = re.search(rb'src="/(assets/index-[a-zA-Z0-9_-]+[.]js)"', html)
    if not match:
        raise ValueError("No Console script")
    return match[1].decode()


def serves(asset, data):
    for delay in (0, 4, 10, 20):
        time.sleep(delay)
        try:
            if entry(public_file("buy")) == asset and public_file(asset) == data:
                return True
        except (OSError, ValueError):
            continue
    return False


def main():
    root = Path(os.environ["RUNNER_TEMP"]) / "tofu/console/bundle"
    require((root / "dist/index.html").is_file() and (root / "dist-worker/index.js").is_file(),
            "Missing production files")
    baseline = current()
    old = baseline[0]
    print("Previous version", old, flush=True)
    require(old == os.environ["PREVIOUS_VERSION"], "Live version changed")
    connections = bindings(old)
    prior_asset = entry(public_file("buy"))
    prior_data = public_file(prior_asset)
    next_asset = entry((root / "dist/index.html").read_bytes())
    next_data = (root / "dist" / next_asset).read_bytes()
    require(prior_data and next_data, "Missing Console script")
    new = upload(root, old, connections)
    print("Uploaded version", new, flush=True)
    require(bindings(new) == connections, "Connection mismatch. No traffic moved")
    live = promote(new, baseline)
    if not serves(next_asset, next_data):
        promote(old, live)
        require(serves(prior_asset, prior_data), "Site unavailable after rollback")
        raise SystemExit("Rolled back after site check failed")
    require(current() == live, "Traffic changed during verification")
    print("100% live", new, os.environ["RELEASE_SHA"])


if __name__ == "__main__":
    main()
