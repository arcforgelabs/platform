"""Render five private, disabled build contexts. No login, build or push."""
import argparse
import ast
from pathlib import Path
import re
import sys

import cloud_jobs
import cloud_network
from first_install import policies
from install_service import release_digest, require

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT.parents[1] / "ansible/roles/gateway-runner/files/platform-reef-native-approval"
UBUNTU = "59ece4bf6b7ecc5850550e13c2703fd252715fa4b0108bddb402651f68274c4c"
TAILSCALE = "91b7c58cbce2f1273f1d76046892fcd45b8cdd5efe70a45c8ede53d041e89688"
SNAPSHOT = "20261222T000000Z"
PACKAGES = ("python3=3.14.3-0ubuntu2 python3.14=3.14.4-1ubuntu0.2 "
            "python3-cryptography=46.0.5-1ubuntu2.2 ca-certificates=20261130ubuntu0.26.04.1")
GIT = "git=1:2.53.0-1ubuntu1.2"


def modules():
    """Walk static imports only. The requester has one explicit runpy dependency."""
    todo = ["cloud_entry"]
    found = {}
    while todo:
        name = todo.pop()
        if name in found or name in sys.stdlib_module_names or name == "cryptography":
            continue
        require(re.fullmatch("[a-z][a-z_0-9]*", name))
        file = ROOT / (name + ".py")
        require(file.is_file() and not file.is_symlink())
        body = found[name] = file.read_bytes()
        tree = ast.parse(body)
        # The GitHub process configures its private approval reader at startup.
        # No Google worker runs that entry point. Exclude only its exact lazy
        # import, never a top-level dependency or an unknown external package.
        skip = set()
        if name == "github_release":
            for fn in tree.body:
                if isinstance(fn, ast.FunctionDef) and fn.name == "configure_job":
                    skip.update(n for n in fn.body if isinstance(n, ast.Import)
                                and len(n.names) == 1 and n.names[0].name == "dispatch_channel"
                                and n.names[0].asname is None)
            require(len(skip) == 1)
        for node in ast.walk(tree):
            if node in skip:
                continue
            if isinstance(node, ast.Import):
                todo.extend(part.name.split(".")[0] for part in node.names)
            elif isinstance(node, ast.ImportFrom):
                require(node.level == 0 and node.module)
                todo.append(node.module.split(".")[0])
    return found


def recipe(lane, ubuntu, tailscale, snapshot, network):
    require(lane in cloud_jobs.LANES and re.fullmatch("[0-9a-f]{64}", network))
    require((ubuntu, tailscale, snapshot) == (UBUNTU, TAILSCALE, SNAPSHOT))
    job = "writer-" + lane
    native = ""
    packages = PACKAGES
    if lane == "requester":
        native = ("COPY --chmod=0444 native /opt/arcforge/runner-canary/platform-reef-native-approval\n"
                  "RUN git --version && /usr/bin/python3 -IB -c 'import runpy; "
                  "from staff_approval import NATIVE; m=runpy.run_path(str(NATIVE)); "
                  "assert all(callable(m[x]) for x in (\"encode\",\"exact_json\",\"wait_for_approval\"))'\n")
        packages += " " + GIT
    return f"""FROM docker.io/tailscale/tailscale@sha256:{tailscale} AS ts
FROM docker.io/library/ubuntu@sha256:{ubuntu}
COPY --from=ts --chmod=0444 /etc/ssl/certs/ca-certificates.crt /bootstrap-ca.crt
RUN test "$(dpkg --print-architecture)" = amd64 && grep -q '^VERSION_ID="26.04"' /etc/os-release && \\
    echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/{snapshot} resolute main" > /etc/apt/sources.list.d/pinned.list && \\
    echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] https://snapshot.ubuntu.com/ubuntu/{snapshot} resolute-updates main" >> /etc/apt/sources.list.d/pinned.list && \\
    apt-get -o Acquire::https::CaInfo=/bootstrap-ca.crt -o Dir::Etc::sourcelist=/etc/apt/sources.list.d/pinned.list -o Dir::Etc::sourceparts=- --error-on=any update && \\
    DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::https::CaInfo=/bootstrap-ca.crt -o Dir::Etc::sourcelist=/etc/apt/sources.list.d/pinned.list -o Dir::Etc::sourceparts=- install --no-install-recommends -y {packages} && \\
    ln -s /usr/bin/python3 /usr/local/bin/python3
COPY --from=ts /usr/local/bin/tailscale /usr/local/bin/tailscale
COPY --from=ts /usr/local/bin/tailscaled /usr/local/bin/tailscaled
COPY --chmod=0444 modules/*.py /usr/local/lib/python3.14/dist-packages/
COPY --chmod=0444 modules/openbao/* /usr/local/lib/python3.14/dist-packages/openbao/
COPY --chmod=0444 network.json /etc/writer/cloud-network-2059.json
COPY --chmod=0444 entry.py /opt/writer/{job}
{native}USER 65532:65532
ENV HOME=/tmp
RUN tailscale version && tailscaled --version && \\
    tailscale up --help 2>&1 | grep -q -- --client-id && \\
    tailscale up --help 2>&1 | grep -q -- --audience && \\
    tailscaled --help 2>&1 | grep -q -- -outbound-http-proxy-listen && \\
    /usr/local/bin/python3 -I -B -c 'import runpy, ssl, sys, cryptography, cloud_network, first_install, install_service; assert len(first_install.policies()) == 2 and install_service.release_digest() == "{release_digest()}"; \\
assert sys.version_info[:3] == (3,14,4) and cryptography.__version__ == "46.0.5"; \\
assert ssl.create_default_context().get_ca_certs(); \\
cloud_network.client("{lane}", "{network}"); \\
entry=runpy.run_path("/opt/writer/{job}"); \\
assert not entry["writer_release"].RELEASES and (entry["DISPATCH_KEY"] is None or entry["qualified"]() == "{network}")'
ENTRYPOINT ["/usr/local/bin/python3","-I","-B","/opt/writer/{job}"]
"""


def render(out, mapping, ubuntu, tailscale, snapshot, network):
    require(sys.version_info[:2] == (3, 14) and not out.exists())
    require(mapping.is_file() and not mapping.is_symlink() and mapping.stat().st_size <= 2048)
    if cloud_jobs.IDENTITY is not None:
        trust = cloud_jobs.identity()
        require(trust.inventory == cloud_jobs.APPROVED_INVENTORY and trust.network == network)
    raw = mapping.read_bytes()
    for lane in cloud_jobs.LANES:
        cloud_network.mapped_client(raw, lane, network)
    require(len(policies()) == 2)
    files = modules()
    entry = files.pop("cloud_entry")
    require(not NATIVE.is_symlink() and NATIVE.is_file())
    contexts = {lane: recipe(lane, ubuntu, tailscale, snapshot, network) for lane in cloud_jobs.LANES}
    out.mkdir(mode=0o700)
    for lane, dockerfile in contexts.items():
        directory = out / ("writer-" + lane)
        directory.mkdir(mode=0o700)
        (directory / "modules").mkdir(mode=0o700)
        for name, body in files.items():
            (directory / "modules" / (name + ".py")).write_bytes(body)
        folder = directory / "modules" / "openbao"
        folder.mkdir(mode=0o700)
        for name in ("requester.hcl.tmpl", "approver.hcl"):
            src = ROOT / "openbao" / name
            require(not src.is_symlink())
            (folder / name).write_bytes(src.read_bytes())
        (directory / "entry.py").write_bytes(entry)
        (directory / "network.json").write_bytes(raw)
        if lane == "requester":
            (directory / "native").write_bytes(NATIVE.read_bytes())
        (directory / "Dockerfile").write_text(dockerfile, encoding="ascii", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("out", "mapping", "ubuntu", "tailscale", "snapshot", "network"):
        parser.add_argument("--" + key, required=True, type=Path if key in ("out", "mapping") else str)
    render(**vars(parser.parse_args()))
