"""Read the provider and state independently to verify a canary receipt."""
from dataclasses import dataclass
import json
import subprocess
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID


LINODE_INSTANCES = "https://api.linode.com/v4/linode/instances"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        return None


@dataclass(frozen=True)
class Observation:
    provider_id: int
    state_id: int
    lineage: UUID


def match(lookup, state, *, expected, slot, lineage):
    rows = lookup["data"]
    if lookup["page"] != 1 or lookup["pages"] != 1 or lookup["results"] != 1 or len(rows) != 1:
        return None
    box, = rows
    if box.get("status") != "running" or any(box.get(key) != value for key, value in expected.items()):
        return None
    provider_id = box["id"]
    if type(provider_id) is not int or provider_id <= 0:
        return None
    if state["version"] != 4 or UUID(state["lineage"]) != lineage:
        return None
    module = f'module.gateway["{slot}"].module.host'
    instances = [
        instance for resource in state["resources"]
        if resource.get("module") == module and resource.get("mode") == "managed"
        and resource["type"] == "linode_instance" and resource["name"] == "gateway"
        for instance in resource["instances"]
    ]
    if len(instances) != 1:
        return None
    instance, = instances
    if instance.get("status") or instance.get("deposed") or instance.get("index_key") is not None:
        return None
    values = instance["attributes"]
    if str(values["id"]) != str(provider_id) or any(values.get(key) != value for key, value in expected.items()):
        return None
    return Observation(provider_id, int(values["id"]), lineage)


class Recovery:
    def __init__(self, *, tofu, workspace, environment, slot, lineage, label, region, size, read_token):
        self.tofu, self.workspace, self.environment = tofu, workspace, environment
        self.slot, self.lineage, self.read_token = slot, lineage, read_token
        self.expected = {"label": label, "region": region, "type": size}

    def observe(self):
        request = Request(LINODE_INSTANCES, headers={
            "Authorization": f"Bearer {self.read_token}",
            "X-Filter": json.dumps({"label": self.expected["label"]}),
        })
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=12) as response:
                lookup = json.loads(response.read(1024 * 1024 + 1))
            if lookup.get("results") != 1:
                return None
            state = json.loads(subprocess.run(
                [self.tofu, "state", "pull"], cwd=self.workspace, env=self.environment,
                stdin=subprocess.DEVNULL, capture_output=True, timeout=45, check=True,
            ).stdout)
            observation = match(lookup, state, expected=self.expected, slot=self.slot, lineage=self.lineage)
            if observation is None:
                return None
            # Import can recover a resource ID while leaving a ForceNew field
            # out of state. Require the reviewed configuration to converge
            # before reporting success, and never apply the recovery plan.
            convergence = subprocess.run(
                [self.tofu, "plan", "-input=false", "-no-color", "-detailed-exitcode"],
                cwd=self.workspace, env=self.environment, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
            )
            return observation if convergence.returncode == 0 else None
        except (OSError, URLError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
            # Unknown visibility or malformed data keeps the effect held.
            return None
