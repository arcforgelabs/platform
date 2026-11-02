#!/usr/bin/env python3
"""Checks on policy.hujson that Tailscale's own "tests" cannot express.

    python3 tofu/tailscale/test-policy.py

First moved from arcforgelabs/infrastructure
scripts/test-operator-agent-rotation.py (platform#18). The `static` job in
.github/workflows/plan.yml runs it on every pull request.
"""
import datetime
import hashlib
import io
import json
import os
import re
import runpy
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest.mock import patch

POLICY = Path(__file__).resolve().parent / "policy.hujson"
REPO = POLICY.parents[2]
EXCEPTIONS = REPO / "docs" / "ssh-exceptions.md"
TAG_EXCEPTIONS = REPO / "docs" / "tag-exceptions.md"
# Tags that an OAuth client holds, not a box (tofu/tailscale/README.md).
CLIENT_TAGS = {"tag:tailscale-apply"}
DEVICES = POLICY.parent / "devices.yaml"
# The one add-on tag a box may carry beside its role tag.
ADD_ON = "tag:remote-desktop"
# A line that turns on Tailscale SSH: `tailscale up/set ... --ssh`, not
# `--ssh=false` and not a comment.
TAILSCALE_SSH = re.compile(r"(?<![\w-])--ssh(?!=false)(?![\w-])")


def policy() -> dict:
    text = POLICY.read_text()
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


class PolicyTests(unittest.TestCase):
    def test_no_agent_tag_joins_the_tailnet(self) -> None:
        # Agents work through pull requests and the support jump host; they
        # do not join the tailnet (platform#194). operator-agent-1 was removed
        # on 27 Oct 2026, so its tag must not come back.
        self.assertNotIn("tag:operator-agent", json.dumps(policy()))


def table_rows(path: Path, first: str, ends_at: int) -> list[dict]:
    """Rows of the Exceptions table in an exceptions file."""
    rows = []
    text = path.read_text().split("## Exceptions", 1)[1]
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or cells[0] in (first, "") or set(cells[0]) <= set("-"):
            continue
        rows.append({"where": cells[0].strip("`"), "ends": cells[ends_at]})
    return rows


def ssh_exceptions() -> list[dict]:
    """Rows of the Exceptions table in docs/ssh-exceptions.md."""
    return table_rows(EXCEPTIONS, "Where", 3)


def tag_exceptions() -> list[dict]:
    """Rows of the Exceptions table in docs/tag-exceptions.md."""
    return table_rows(TAG_EXCEPTIONS, "Item", 3)


def devices() -> dict:
    """Tags of each device in devices.yaml, read without a YAML library."""
    found, name, in_tags = {}, None, False
    for line in DEVICES.read_text().splitlines():
        code = line.split("#", 1)[0].rstrip()
        m = re.match(r"^  ([a-z0-9-]+):$", code)
        if m:
            name, in_tags = m.group(1), False
            found[name] = []
        elif name and re.match(r"^    tags:$", code):
            in_tags = True
        elif name and in_tags and re.match(r"^      - (tag:[a-z0-9-]+)$", code):
            found[name].append(code.split("- ", 1)[1])
        elif re.match(r"^    \S", code):
            in_tags = False
    return found


def join_lines() -> dict:
    """The tags on each --advertise-tags line in a cloud-init template."""
    found = {}
    for path in (REPO / "tofu").rglob("*.tftpl"):
        for line in path.read_text(errors="replace").splitlines():
            m = re.search(r"--advertise-tags=(\S+)", line.split("#", 1)[0])
            if m:
                found.setdefault(str(path.relative_to(REPO)), []).append(m.group(1).split(","))
    return found


def tags_in_code() -> set:
    """Every tag a box in code joins with."""
    tags = {t for runs in join_lines().values() for run in runs for t in run}
    for path in (REPO / "tofu").rglob("*.tf"):
        if POLICY.parent in path.parents:
            continue
        for m in re.finditer(r"tags\s*=\s*\[([^\]]*)\]", path.read_text(errors="replace")):
            tags |= set(re.findall(r'"(tag:[a-z0-9-]+)"', m.group(1)))
    for d in devices().values():
        tags |= set(d)
    return tags


class OneSshDoorTests(unittest.TestCase):
    """One SSH door per box (Samuel, 26 Oct 2026, platform#194)."""

    def test_every_exception_has_a_date_that_has_not_passed(self) -> None:
        today = datetime.date.today()
        for row in ssh_exceptions():
            ends = datetime.date.fromisoformat(row["ends"])
            self.assertGreaterEqual(ends, today, f"SSH exception {row['where']} ended on {ends}")

    def test_every_tailscale_ssh_rule_is_an_exception(self) -> None:
        listed = {row["where"] for row in ssh_exceptions()}
        for rule in policy()["ssh"]:
            for dst in rule["dst"]:
                self.assertIn(dst, listed, f"ssh rule to {dst} has no row in docs/ssh-exceptions.md")

    def test_no_code_turns_on_tailscale_ssh_outside_an_exception(self) -> None:
        listed = {row["where"] for row in ssh_exceptions()}
        found = []
        for top in ("tofu", "ansible"):
            for path in (REPO / top).rglob("*"):
                if path.suffix not in (".tftpl", ".yaml", ".yml", ".sh", ".j2", ".tf"):
                    continue
                for line in path.read_text(errors="replace").splitlines():
                    code = line.split("#", 1)[0]
                    if TAILSCALE_SSH.search(code):
                        found.append(str(path.relative_to(REPO)))
        for f in found:
            self.assertTrue(any(f.startswith(w.rstrip("/") + "/") for w in listed), f"{f} turns on Tailscale SSH and is not in docs/ssh-exceptions.md")


class OneTagPerBoxTests(unittest.TestCase):
    """One role tag per box, plus the remote desktop add-on (platform#194)."""

    def test_every_exception_has_a_date_that_has_not_passed(self) -> None:
        today = datetime.date.today()
        for row in tag_exceptions():
            ends = datetime.date.fromisoformat(row["ends"])
            self.assertGreaterEqual(ends, today, f"tag exception {row['where']} ended on {ends}")

    def test_each_box_stack_joins_with_one_tag(self) -> None:
        for path, runs in join_lines().items():
            for run in runs:
                self.assertEqual(len(run), 1, f"{path} joins with {run}: one role tag per box")

    def test_each_device_has_one_role_tag_or_an_exception(self) -> None:
        listed = {row["where"] for row in tag_exceptions()}
        for name, tags in devices().items():
            roles = [t for t in tags if t != ADD_ON]
            if name in listed:
                continue
            self.assertLessEqual(len(roles), 1, f"{name} in devices.yaml has role tags {roles}")

    def test_each_tag_owner_has_a_box_in_code_or_an_exception(self) -> None:
        listed = {row["where"] for row in tag_exceptions()}
        in_code = tags_in_code() | CLIENT_TAGS
        for tag in policy()["tagOwners"]:
            self.assertTrue(tag in in_code or tag in listed, f"{tag} has no box in code and no row in docs/tag-exceptions.md")


class ValidationTests(unittest.TestCase):
    """The external-data command must fail closed without logging credentials."""

    def run_validator(self, validation_error=None, validation_body=b"{}"):
        main = runpy.run_path(str(POLICY.parent / "validate-policy.py"))["main"]
        body = b'{"tests": []}'
        token = "fixture-access-token-not-a-credential"

        def respond(request, timeout):
            self.assertEqual(request.get_method(), "POST")
            if request.full_url == "https://api.tailscale.com/api/v2/oauth/token":
                fields = urllib.parse.parse_qs(request.data.decode())
                self.assertNotIn("scope", fields)
                self.assertEqual(fields["grant_type"], ["client_credentials"])
                return io.BytesIO(json.dumps({"access_token": token}).encode())
            self.assertEqual(request.full_url,
                             "https://api.tailscale.com/api/v2/tailnet/-/acl/validate")
            self.assertEqual(request.data, body)
            self.assertEqual(request.get_header("Authorization"), "Bearer " + token)
            if validation_error is not None:
                raise validation_error
            response = io.BytesIO(validation_body)
            response.status = 200
            return response

        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {
            "TAILSCALE_OAUTH_CLIENT_ID": "fixture-client",
            "TAILSCALE_OAUTH_CLIENT_SECRET": "fixture-secret-not-a-credential",
        }), patch("urllib.request.urlopen", side_effect=respond), \
                patch("sys.stdin", io.StringIO(json.dumps({"policy": body.decode()}))), \
                patch("sys.stdout", out), patch("sys.stderr", err):
            code = main()
        self.assertNotIn(token, out.getvalue() + err.getvalue())
        self.assertNotIn("fixture-secret-not-a-credential", out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_validation_success_returns_only_policy_digest(self):
        code, out, err = self.run_validator()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {
            "validated_sha256": hashlib.sha256(b'{"tests": []}').hexdigest(),
        })
        self.assertEqual(err, "")

    def test_validation_or_access_failure_stops_plan_without_response_body(self):
        for status in (400, 401, 403):
            with self.subTest(status=status):
                error = urllib.error.HTTPError(
                    "https://api.tailscale.com", status,
                    "fixture-secret-not-a-credential", {},
                    io.BytesIO(b"fixture-secret-not-a-credential"))
                code, out, err = self.run_validator(error)
                self.assertEqual(code, 1)
                self.assertEqual(out, "")
                self.assertIn(f"HTTP {status}", err)
        code, out, err = self.run_validator(urllib.error.URLError("fixture-secret-not-a-credential"))
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("no policy was applied", err)
        # The live API uses HTTP 200 for failed tests, not HTTP 400.
        failed = b'{"message":"test(s) failed","data":[{"errors":["want: Drop, got: Accept"]}]}'
        code, out, err = self.run_validator(validation_body=failed)
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("no policy was applied", err)


if __name__ == "__main__":
    unittest.main(verbosity=2)
