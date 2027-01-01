"""Run one gateway pass under the private Platform GitHub App."""
import json
import os
from pathlib import Path
import runpy
import sys
import urllib.error
import urllib.parse
import urllib.request

# Only the immutable, root-owned release directory is importable under python -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import watch
from pack import REPO, require

APP = "6490313"
INSTALLATION = 200038878
PERMISSIONS = {"actions": "read", "deployments": "write", "issues": "write"}
PREFIX = "/repos/" + REPO + "/"


class Monitor:
    def __init__(self, helpers, token):
        self.helpers = helpers
        self.token = token

    def api(self, path, body=None):
        return self.helpers["github"]("GET" if body is None else "POST", PREFIX + path, self.token, body)

    def job_log(self, job):
        # GitHub returns a short-lived URL. Never send the installation token to storage.
        require(type(job) is int and job > 0, "Unexpected job")
        request = urllib.request.Request("https://api.github.com" + PREFIX + f"actions/jobs/{job}/logs",
                                         headers={"Authorization": "Bearer " + self.token})
        try:
            with self.helpers["_opener"].open(request, timeout=30):
                raise ValueError("Expected job log redirect")
        except urllib.error.HTTPError as error:
            with error:
                if error.code != 302:
                    raise
                location = error.headers["Location"]
        target = urllib.parse.urlsplit(location)
        require(target.scheme == "https" and target.hostname and
                target.hostname.endswith((".blob.core.windows.net", ".actions.githubusercontent.com")),
                "Unexpected job log host")
        with self.helpers["_opener"].open(location, timeout=30) as response:
            data = response.read(8_388_609)
            require(len(data) <= 8_388_608, "Oversized job log")
            return data.decode("utf-8")

    def issues(self, marker):
        query = urllib.parse.urlencode({"q": f'repo:{REPO} is:issue in:title "{marker}"'})
        result = self.helpers["github"]("GET", "/search/issues?" + query, self.token)
        require(not result["incomplete_results"] and len(result["items"]) == result["total_count"],
                "Incomplete issue search")
        return [{"title": item["title"], "url": item["html_url"]} for item in result["items"]]


def main():
    helpers = runpy.run_path(str(Path(__file__).with_name("github_token.py")))
    key = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "monitor.pem"
    jwt = helpers["app_jwt"](APP, str(key))
    grant = helpers["github"]("POST", f"/app/installations/{INSTALLATION}/access_tokens", jwt,
                              {"repositories": ["platform"], "permissions": PERMISSIONS})
    token = grant["token"]
    try:
        scope = helpers["github"]("GET", "/installation/repositories", token)
        require(scope["total_count"] == 1 and scope["repositories"][0]["full_name"] == REPO, "Wrong repository")
        require(grant["permissions"] == dict(PERMISSIONS, metadata="read") or
                grant["permissions"] == PERMISSIONS, "Wrong permissions")
        watch.monitor = Monitor(helpers, token)
        watch.main()
    finally:
        helpers["github"]("DELETE", "/installation/token", token)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Do not log signed storage URLs or response bodies.
        raise SystemExit("Monitor failed: " + type(error).__name__) from None
