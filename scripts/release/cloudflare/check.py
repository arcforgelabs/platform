"""Run the real plan lifecycle against a fixed local output. No providers."""
from contextlib import contextmanager
import json
from pathlib import Path
import signal
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from console_executor import Plan, digest, require


class Local:
    variable_names = ()

    def __init__(self, base):
        self.home = base / "scratch"
        self.home.mkdir()
        self.root = base / "tofu/console"
        self.root.mkdir(parents=True)
        for name in ("customers", "catalogue"):
            (base / name).mkdir()

    def workspace(self):
        return self.root, Path("/usr/bin/tofu"), self.home

    @contextmanager
    def credentials(self, purpose):
        require(purpose in ("plan", "apply"), "unexpected operation")
        # Non-credentials satisfy the executor's fixed variable contract.
        yield dict.fromkeys(("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                            "TF_VAR_state_passphrase", "CLOUDFLARE_API_TOKEN"), "unused")


def check():
    with tempfile.TemporaryDirectory() as tmp:
        local = Local(Path(tmp))
        config = local.root / "main.tf"
        config.write_text('output "proof" { value = "console-local-2059" }\n')
        plan = Plan(local, {"tofu/console/main.tf": digest(config.read_bytes())})
        with plan.create():
            saved = plan.read()
            shown = plan.show(saved)
            require(shown["output_changes"]["proof"]["after"] == "console-local-2059"
                    and not shown.get("resource_changes"), "wrong plan")
            # Only this fixed local output in an empty temporary directory.
            plan.guard = lambda: not (local.root / "terraform.tfstate").exists()
            require(plan.apply(saved) == 0, "local apply failed")
            state = json.loads((local.root / "terraform.tfstate").read_bytes())
            require(not state["resources"] and state["outputs"]["proof"]["value"] ==
                    "console-local-2059", "local readback failed")
        require(plan.fd is None, "plan still open")
    require(not Path(tmp).exists(), "workspace retained")


if __name__ == "__main__":
    signal.alarm(60)
    check()
    print("console-local-2059-ok")
