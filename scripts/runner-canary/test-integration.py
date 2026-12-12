"""Exercise writer, peer authentication and committed permits in disposable WSL."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import Mock
from uuid import UUID

from bridge import bridge
from recovery import Observation
from transport import WriterSocket
from writer import Approval, BUCKET, PostgresPermit, Writer


def submit(endpoint, generation, operation):
    payload = json.dumps({"generation": int(generation), "operation": operation})
    result = BytesIO()
    assert bridge(BytesIO(payload.encode() + b"\n"), result, endpoint) == 0
    print(result.getvalue().decode().strip())


def main():
    pg_socket = Path(os.environ["PGHOST"])
    assert pg_socket.is_absolute() and pg_socket.parent.name.startswith("arcforge-canary-db.")
    psql = Path(os.environ["PSQL_FIXTURE"])
    with tempfile.TemporaryDirectory(prefix="canary-writer-integration-", dir="/tmp") as directory:
        root = Path(directory)
        root.chmod(0o711)
        endpoint = root / "writer.sock"
        private = root / "private"
        private.mkdir(mode=0o700)
        plan = private / "reviewed.plan"
        plan.write_bytes(b"fixture saved plan")
        digest = hashlib.sha256(plan.read_bytes()).hexdigest()
        (private / ".terraform").mkdir()
        (private / ".terraform/terraform.tfstate").write_text(json.dumps({
            "backend": {"type": "s3", "config": {
                "bucket": BUCKET, "workspace_key_prefix": "boxes", "key": "terraform.tfstate",
                "use_lockfile": True, "endpoints": {"s3": "https://fixture.invalid"},
            }},
        }))
        marker = private / "apply-calls"
        tofu = private / "tofu-fixture"
        tofu.write_text('#!/bin/sh\nprintf "%s\\n" "$1" >> "$MARKER"\nexit 1\n')
        tofu.chmod(0o700)
        approval = Approval(UUID("10000000-0000-0000-0000-000000000000"), "c7k2mq", "b4m6qz", digest,
                            UUID("20000000-0000-0000-0000-000000000000"), 2000, "https://fixture.invalid",
                            3000, int(time.time()) + 600, "c" * 64)
        recovery = Mock()
        recovery.observe.return_value = Observation(901, 901, UUID("30000000-0000-0000-0000-000000000000"))
        permit = PostgresPermit(psql, dict(os.environ, PGUSER="canary_fixture_writer"))
        writer = Writer(approval, permit, tofu, private, plan,
                        {"TF_WORKSPACE": "box-b4m6qz", "MARKER": str(marker)}, recovery)
        os_users = {pwd.getpwnam("daemon").pw_uid: "canary_fixture_a", pwd.getpwnam("nobody").pw_uid: "canary_fixture_b"}

        def db(role, statement):
            return subprocess.run([psql, "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", role, "-c", statement],
                                  text=True, capture_output=True, timeout=10, check=True).stdout.strip()

        def ask(user, generation, operation):
            account = pwd.getpwnam(user)
            result = subprocess.run(
                [sys.executable, "-B", __file__, "submit", str(endpoint), str(generation), operation],
                user=account.pw_uid, group=account.pw_gid, extra_groups=[],
                env={"PYTHONPATH": os.environ["PYTHONPATH"]}, capture_output=True, text=True, timeout=15, check=True,
            )
            return json.loads(result.stdout)["status"]

        claim = f"SELECT runner_canary.claim('{approval.grant}')"
        db("fixture_owner", f"""
            UPDATE runner_canary.admission
            SET generation = 0, holder = NULL, lease_until = NULL, intent_generation = NULL,
                create_exited = false, completion_generation = NULL, provider_id = NULL, state_lineage = NULL,
                plan_sha256 = '{digest}', expires_at = to_timestamp({approval.expires_at});
        """)
        assert db("canary_fixture_a", claim) == "1"
        with WriterSocket(endpoint, writer, os_users) as server:
            endpoint.chmod(0o666)
            loop = threading.Thread(target=server.serve_forever)
            loop.start()
            try:
                assert ask("daemon", 1, "create") == "reconcile"
                assert marker.read_text().splitlines() == ["apply"]
                db("fixture_owner", "UPDATE runner_canary.admission SET lease_until = clock_timestamp() - interval '1 second'")
                assert db("canary_fixture_b", claim) == "2"
                assert ask("daemon", 1, "reconcile") == "hold"
                assert ask("nobody", 2, "create") == "hold"
                assert ask("nobody", 2, "reconcile") == "completed"
                assert marker.read_text().splitlines() == ["apply"]
                assert db("fixture_owner", "SELECT provider_id, completion_generation FROM runner_canary.admission") == "901|2"
            finally:
                server.shutdown()
                loop.join()
    print("Assembled writer called apply once and recorded Runner B's receipt through the real PostgreSQL permit.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["submit"]:
        submit(*sys.argv[2:])
    else:
        main()
