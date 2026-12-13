"""Exercise writer, peer authentication and committed permits in disposable WSL."""
from contextlib import contextmanager
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import Mock
from uuid import UUID

from admit import admit, reviewed_inputs
from bridge import bridge
from recovery import Observation
from staff_approval import request_for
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
        now = int(time.time())
        entity = "80000000-0000-0000-0000-000000000000"
        manifest = {
            "grant": "10000000-0000-0000-0000-000000000000", "account": "c7k2mq", "slot": "b4m6qz",
            "plan_sha256": digest, "effect": "20000000-0000-0000-0000-000000000000",
            "monthly_quote_cents": 2000, "monthly_cap_cents": 3000, "state_endpoint": "https://fixture.invalid",
            "state_lineage": "30000000-0000-0000-0000-000000000000", "expires_at": now + 120,
            "linode_label": "fixture", "linode_region": "ap-southeast", "linode_size": "g6-standard-2",
            "writer": "fixture-host", "source": "b" * 40, "deploy": 781, "resource_changes_sha256": "c" * 64,
            "backend_sha256": "e" * 64, "creates": ['module.gateway["b4m6qz"].module.host.linode_instance.gateway'],
            "configuration_sha256": "f" * 64,
            "runners": {"a": {"uid": 1, "db_user": "canary_fixture_a"},
                        "b": {"uid": 2, "db_user": "canary_fixture_b"}},
        }
        proof = json.dumps(request_for(manifest, entity, hostname="fixture-host", now=now, nonce="fixture")).encode()
        terms = reviewed_inputs(manifest, proof, {"staff_entity_id": entity, "db_writer": "canary_fixture_writer"},
                                hostname="fixture-host", now=now)
        approval = Approval(UUID(terms["grant"]), terms["account"], terms["slot"], digest, UUID(terms["effect"]),
                            terms["monthly_quote_cents"], manifest["state_endpoint"], terms["monthly_cap_cents"],
                            terms["expires_at"], terms["proof_sha256"])
        recovery = Mock()
        recovery.observe.return_value = Observation(901, 901, UUID("30000000-0000-0000-0000-000000000000"))
        permit = PostgresPermit(psql, dict(os.environ, PGUSER="canary_fixture_writer"))

        @contextmanager
        def fixture_reply_drop(runner, generation):
            yield None
            assert permit.record_provider_receipt(approval, runner, generation, 901)

        writer = Writer(approval, permit, tofu, private, plan,
                        {"TF_WORKSPACE": "box-b4m6qz", "MARKER": str(marker)}, recovery,
                        reply_drop=fixture_reply_drop)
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
        db("fixture_owner", "TRUNCATE runner_canary.admission")
        assert db("fixture_owner", """
            SELECT has_column_privilege('canary_fixture_admitter', 'runner_canary.admission', 'slot', 'INSERT'),
                   has_column_privilege('canary_fixture_admitter', 'runner_canary.admission', 'provider_receipt_id', 'INSERT'),
                   has_table_privilege('canary_fixture_admitter', 'runner_canary.admission', 'UPDATE'),
                   has_table_privilege('canary_fixture_admitter', 'runner_canary.admission', 'DELETE')
        """) == "t|f|f|f"
        admitter = dict(os.environ, PGUSER="canary_fixture_admitter")
        assert not admit(psql, admitter, terms | {"expires_at": now - 1})
        assert admit(psql, admitter, terms)
        try:
            admit(psql, admitter, terms)
        except subprocess.CalledProcessError as error:
            assert "duplicate key" in error.stderr
        else:
            raise AssertionError("a second admission should not replace the first")
        assert db("canary_fixture_a", claim) == "1"
        with WriterSocket(endpoint, writer, os_users) as server:
            endpoint.chmod(0o666)
            loop = threading.Thread(target=server.serve_forever)
            loop.start()
            try:
                assert ask("daemon", 1, "create") == "reconcile"
                assert marker.read_text().splitlines() == ["apply"]
                assert db("fixture_owner", "SELECT provider_receipt_id FROM runner_canary.admission") == "901"
            finally:
                server.shutdown()
                loop.join()

        successor = root / "successor"
        endpoint = root / "successor.sock"
        successor.mkdir(mode=0o700)
        shutil.copytree(private / ".terraform", successor / ".terraform")
        replacement_plan = successor / "reviewed.plan"
        replacement_plan.write_bytes(b"fixture saved plan")
        replacement_tofu = Path(shutil.copy2(tofu, successor / "tofu-fixture"))
        replacement_marker = successor / "apply-calls"
        replacement = Writer(approval, PostgresPermit(psql, permit.environment), replacement_tofu, successor,
                             replacement_plan, writer.environment | {"MARKER": str(replacement_marker)}, recovery)
        with WriterSocket(endpoint, replacement, os_users) as server:
            endpoint.chmod(0o666)
            loop = threading.Thread(target=server.serve_forever)
            loop.start()
            try:
                db("fixture_owner", "UPDATE runner_canary.admission SET lease_until = clock_timestamp() - interval '1 second'")
                assert db("canary_fixture_b", claim) == "2"
                assert ask("daemon", 1, "reconcile") == "hold"
                assert ask("nobody", 2, "create") == "hold"
                assert ask("nobody", 2, "reconcile") == "completed"
                assert marker.read_text().splitlines() == ["apply"]
                assert not replacement_marker.exists()
                assert db("fixture_owner", "SELECT provider_receipt_id, provider_id, completion_generation FROM runner_canary.admission") == "901|901|2"
            finally:
                server.shutdown()
                loop.join()
    print("Assembled writer called apply once and recorded Runner B's receipt through the real PostgreSQL permit.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["submit"]:
        submit(*sys.argv[2:])
    else:
        main()
