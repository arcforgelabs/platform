"""Allow Core's local-vault test only for the reviewed Bitwarden installation."""

import hashlib
import re
import subprocess


# Platform 5b539505 / Core b8ef5dd0: identical OpenClaw and CLI versions,
# Vaultwarden image, source list and pack commands. Only the defaults source
# and temporary directory differ. Review both harnesses before changing pins.
ROLE = "ansible/roles/openclaw-gateway/"
E2E = "extensions/bitwarden/e2e/"
PRIVATE = {
    ROLE + "tasks/bitwarden.yml": ("100644", "819b566c1a4a75c07ec80815ed2fb3762aba9837"),
    E2E + "run.sh": ("100755", "e37321eebc3bdc89b1a53017c88dc669f38642d6"),
}
PUBLIC = {
    E2E + "versions.yml": ("100644", "dbaa214240e45dd2fed67769b964423b952a89b7"),
    E2E + "run.sh": ("100644", "a9898c98be02db163dde60eaabd881ca53bcfc96"),
}


DEFAULTS = ROLE + "defaults/main.yml"
# Reviewed OpenClaw version and all single-line Bitwarden defaults, in file
# order. The private shell test reads the version, CLI version and file list
# by line. Those three lines equal Core's pinned versions.yml byte for byte.
VAULT_DEFAULTS_SHA256 = "a64365622663d1d641256a41c3d34ba6b90d155beae89b7c339ab290c6990ebd"


def defaults_match(entry):
    if not entry or entry[0] != "100644" or not re.fullmatch("[0-9a-f]{40}", entry[1]):
        return False
    try:
        # Check the exact indexed blob supplied by the importer, never a
        # different copy in the worktree.
        data = subprocess.check_output(["git", "cat-file", "blob", entry[1]], timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    relevant = (b"openclaw_gateway_version:", b"openclaw_gateway_bitwarden")
    lines = (line for line in data.split(b"\n") if line.lstrip(b" \t'\"").startswith(relevant))
    return hashlib.sha256(b"".join(line + b"\n" for line in lines)).hexdigest() == VAULT_DEFAULTS_SHA256


def matches(private, public, owned, plugins, groups):
    # The plugin matcher has checked the complete package, including modes
    # and every shared file. The npm job alone cannot prove the browser flow.
    return ("bitwarden" in plugins and "Autofill with a local test vault" in groups
            and E2E + "run.mjs" in owned
            and all(private.get(p) == entry for p, entry in PRIVATE.items())
            and all(public.get(p) == entry for p, entry in PUBLIC.items())
            and defaults_match(private.get(DEFAULTS)))
