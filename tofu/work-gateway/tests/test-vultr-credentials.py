#!/usr/bin/env python3
"""Exercise the root's real pinned Vultr provider with synthetic credentials only.

Run after init -backend=false; TOFU may name the installed OpenTofu executable.
A new-resource targeted plan configures the provider without any API request.
This is not live credential, ACL, refresh or apply acceptance.
"""
import os
from pathlib import Path
import subprocess
import time

stack = Path(__file__).resolve().parents[1]
command = [os.environ.get("TOFU", "tofu"), f"-chdir={stack}", "test", "-no-color",
           "-test-directory=tests/credentials"]
# Do not inherit real provider credentials, TF_VAR inputs or debug logging.
env = {key: os.environ[key] for key in ("PATH", "HOME") if key in os.environ}
started = time.monotonic()
for name, credentials, success in (
    ("plan TF_VAR credential", {"TF_VAR_vultr_api_key": "synthetic-plan-key"}, True),
    ("apply environment fallback", {"VULTR_API_KEY": "synthetic-apply-key"}, True),
    ("missing credentials refused", {}, False),
):
    result = subprocess.run(command, env=env | credentials, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    if (result.returncode == 0) != success or (not success and 'api_key' not in result.stdout):
        raise AssertionError(f"{name}: unexpected provider result\n{result.stdout}")
    print(f"PASS: {name}")
print(f"Vultr configuration proof: {time.monotonic() - started:.2f}s")
