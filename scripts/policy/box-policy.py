#!/usr/bin/env python3
"""The box gate: every server in code must be built safe.

    python3 -I scripts/policy/box-policy.py [ROOT]

ROOT is the repo by default. The tests point it at small fake repos under
scripts/policy/fixtures/. It reads the OpenTofu code itself, so it needs no
provider, no credential and no plan, and it fails closed: a server type it
has no rules for fails too.

Rules (docs/box-exceptions.md lists the dated exceptions):

  BOX-NEW-1  A server resource of a type this gate has no rules for.
  BOX-FW-1   A Linode server with no Cloud Firewall from the same stack.
  BOX-FW-2   A Linode Cloud Firewall whose inbound policy is not DROP.
  BOX-FW-3   A Linode Cloud Firewall with an inbound rule.
  BOX-FW-4   A Vultr server with no firewall group from the same stack.
  BOX-FW-5   A Vultr rule other than the fixed no-port activation rule.
  BOX-FW-6   A Google Cloud server not on a subnetwork from the same stack
             (the project's "default" network allows SSH from the internet).
  BOX-FW-7   A Google Cloud firewall rule that allows ingress.
  BOX-FW-8   A Vultr bare metal server whose first boot has no host firewall
             that drops inbound traffic (bare metal takes no firewall group).
  BOX-OS-1   A server that is not on the latest Ubuntu LTS (26.04).
  BOX-SSH-1  A first-boot template that does not turn off SSH passwords, or
             that lets root sign in with a password.
  BOX-SSH-2  A first-boot host firewall that does not drop by default, or that
             accepts a TCP port from outside the tailnet.
  BOX-SEC-1  A file under secrets/ that SOPS did not encrypt, or an age
             private key anywhere in the repo.
  BOX-EXC-1  An exception whose end date has passed.

Tailscale SSH and the one-tag rule are in tofu/tailscale/test-policy.py.
"""
import datetime
import re
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[2]

# Every resource type that makes a server. Only RULED have rules; any other
# fails BOX-NEW-1 until this gate learns it.
BOX_TYPES = {
    "linode_instance",
    "vultr_instance",
    "vultr_bare_metal_server",
    "aws_instance",
    "azurerm_linux_virtual_machine",
    "azurerm_windows_virtual_machine",
    "digitalocean_droplet",
    "google_compute_instance",
    "hcloud_server",
}
RULED = {"linode_instance", "vultr_instance", "vultr_bare_metal_server", "google_compute_instance"}
LINODE_UBUNTU = "linode/ubuntu26.04"
# Canonical's Ubuntu 26.04 LTS image families on Compute Engine.
GOOGLE_UBUNTU = {"ubuntu-os-cloud/ubuntu-2604-lts-amd64", "ubuntu-os-cloud/ubuntu-2604-lts-arm64"}
# Vultr /v2/os ids, read 26 Oct 2026 (tofu/staff-keycloak-host/variables.tf).
VULTR_UBUNTU = {2760: "Ubuntu 26.04 LTS", 2284: "Ubuntu 24.04 LTS"}
VULTR_LATEST = 2760

AGE_KEY = re.compile(r"AGE-SECRET-KEY-1[0-9A-Z]{20,}")


def strip_comments(text: str) -> str:
    """HCL without comments, with strings and heredocs kept as they are."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("<<", i):
            m = re.match(r"<<-?([A-Za-z_]+)\n", text[i:])
            if not m:
                out.append(c)
                i += 1
                continue
            end = re.compile(r"^\s*" + m.group(1) + r"\s*$", re.M).search(text, i + m.end())
            stop = end.end() if end else n
            out.append(text[i:stop])
            i = stop
        elif c == "#" or text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def blocks(text: str, kind: str):
    """Yield (labels, body) for each top-level `kind "a" "b" { ... }`."""
    for m in re.finditer(r'(?m)^' + kind + r'((?:\s+"[^"]*")*)\s*\{', text):
        depth, i = 1, m.end()
        while depth and i < len(text):
            if text[i] == '"':
                j = i + 1
                while j < len(text) and text[j] != '"':
                    j += 2 if text[j] == "\\" else 1
                i = j
            elif text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        yield re.findall(r'"([^"]*)"', m.group(1)), text[m.end() : i - 1]


def top_level(body: str) -> str:
    """Only the lines of a block body at depth 0 (not inside a nested block)."""
    keep, depth = [], 0
    for line in body.splitlines():
        if depth == 0:
            keep.append(line)
        depth += line.count("{") - line.count("}")
        depth = max(depth, 0)
    return "\n".join(keep)


def attr(body: str, name: str):
    m = re.search(r"(?m)^\s*" + name + r"\s*=\s*(.+?)\s*$", top_level(body))
    return m.group(1) if m else None


class Stack:
    def __init__(self, path: Path):
        self.path = path
        self.resources = {}  # (type, name) -> body
        self.variables = {}  # name -> default expression
        self.modules = {}  # name -> body
        for tf in sorted(path.glob("*.tf")):
            text = strip_comments(tf.read_text(errors="replace"))
            for labels, body in blocks(text, "resource"):
                if len(labels) == 2:
                    self.resources[tuple(labels)] = body
            for labels, body in blocks(text, "module"):
                if labels:
                    self.modules[labels[0]] = body
            for labels, body in blocks(text, "variable"):
                if labels:
                    self.variables[labels[0]] = attr(body, "default")

    def value(self, expr):
        """A literal, or the default of the var it names."""
        if expr is None:
            return None
        m = re.fullmatch(r"var\.([A-Za-z0-9_]+)", expr)
        if m:
            expr = self.variables.get(m.group(1))
        return None if expr is None else expr.strip().strip('"')

    def of_type(self, kind: str):
        return {name: body for (t, name), body in self.resources.items() if t == kind}


def exceptions(root: Path, today: datetime.date):
    """Rows of docs/box-exceptions.md: {(rule, where)}, and expired rows."""
    path = root / "docs" / "box-exceptions.md"
    found, expired = set(), []
    if not path.exists():
        return found, expired
    text = path.read_text().split("## Exceptions", 1)[-1]
    for line in text.splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) != 6 or cells[0] in ("Rule", "") or set(cells[0]) <= set("-"):
            continue
        rule, where, ends = cells[0], cells[1].rstrip("/"), cells[4]
        try:
            ended = datetime.date.fromisoformat(ends) < today
        except ValueError:
            ended = True
        if ended:
            expired.append(f"BOX-EXC-1 docs/box-exceptions.md: {rule} {where} ended {ends}")
        else:
            found.add((rule, where))
    return found, expired


def template_of(stack: Stack, body: str):
    m = re.search(r'templatefile\(\s*"\$\{path\.module\}/([^"]+)"', body)
    return stack.path / m.group(1) if m else None


def check_template(where: str, tpl: Path, problems: list) -> None:
    text = tpl.read_text(errors="replace")
    code = "\n".join(l.split("#", 1)[0] for l in text.splitlines())
    if not re.search(r"(?m)^\s*PasswordAuthentication\s+no\b", code):
        problems.append(("BOX-SSH-1", where, f"{tpl.name} does not set PasswordAuthentication no"))
    if re.search(r"(?mi)^\s*(PasswordAuthentication\s+yes|PermitRootLogin\s+yes|PermitEmptyPasswords\s+yes)\b", code):
        problems.append(("BOX-SSH-1", where, f"{tpl.name} lets a password or root password in"))
    for chain in re.finditer(r"hook input[^;]*;\s*policy (\w+);(.*?)\n\s*\}", code, re.S):
        if chain.group(1) != "drop":
            problems.append(("BOX-SSH-2", where, f"{tpl.name}: the input chain policy is {chain.group(1)}, not drop"))
        for rule in chain.group(2).splitlines():
            if re.search(r"\btcp\s+dport\b", rule) and "accept" in rule and 'iifname "tailscale0"' not in rule:
                problems.append(("BOX-SSH-2", where, f"{tpl.name}: TCP accepted from outside the tailnet: {rule.strip()}"))


def check_stack(root: Path, stack: Stack, problems: list) -> None:
    where = str(stack.path.relative_to(root))
    for (kind, name) in stack.resources:
        if kind in BOX_TYPES and kind not in RULED:
            problems.append(("BOX-NEW-1", where, f"{kind}.{name}: this gate has no rules for {kind} yet"))

    firewalls = stack.of_type("linode_firewall")
    for name, body in stack.of_type("linode_instance").items():
        ref = attr(body, "firewall_id") or ""
        # One box, or one per for_each key with its own firewall (#675).
        m = re.fullmatch(r"linode_firewall\.([A-Za-z0-9_-]+)(?:\[each\.key\])?\.id", ref)
        if not m or m.group(1) not in firewalls:
            problems.append(("BOX-FW-1", where, f"linode_instance.{name} has no firewall_id from a linode_firewall in this stack"))
        image = stack.value(attr(body, "image"))
        if image != LINODE_UBUNTU:
            problems.append(("BOX-OS-1", where, f"linode_instance.{name} image is {image}, not {LINODE_UBUNTU}"))
        tpl = template_of(stack, body)
        if tpl is None or not tpl.exists():
            problems.append(("BOX-SSH-1", where, f"linode_instance.{name} has no first-boot template to check"))
        else:
            check_template(where, tpl, problems)
    for name, body in firewalls.items():
        policy = stack.value(attr(body, "inbound_policy"))
        if policy != "DROP":
            problems.append(("BOX-FW-2", where, f"linode_firewall.{name} inbound_policy is {policy}, not DROP"))
        if re.search(r"(?m)^\s*inbound\s*\{", body):
            problems.append(("BOX-FW-3", where, f"linode_firewall.{name} has an inbound rule"))

    # A module call may pass its own image to a box module.
    for name, body in stack.modules.items():
        image, os_id = stack.value(attr(body, "image")), stack.value(attr(body, "os_id"))
        if image is not None and image != LINODE_UBUNTU:
            problems.append(("BOX-OS-1", where, f"module.{name} passes image {image}, not {LINODE_UBUNTU}"))
        if os_id is not None and os_id != str(VULTR_LATEST):
            problems.append(("BOX-OS-1", where, f"module.{name} passes os_id {os_id}, not {VULTR_LATEST}"))

    groups = stack.of_type("vultr_firewall_group")
    for name, body in stack.of_type("vultr_instance").items():
        ref = attr(body, "firewall_group_id") or ""
        # One box, or a box made only with its own counted group ([0]).
        m = re.fullmatch(r"vultr_firewall_group\.([A-Za-z0-9_-]+)(?:\[0\])?\.id", ref)
        if not m or m.group(1) not in groups:
            problems.append(("BOX-FW-4", where, f"vultr_instance.{name} has no firewall_group_id from a vultr_firewall_group in this stack"))
        os_id = stack.value(attr(body, "os_id"))
        if os_id != str(VULTR_LATEST):
            seen = VULTR_UBUNTU.get(int(os_id), "an unknown OS") if (os_id or "").isdigit() else "not set"
            problems.append(("BOX-OS-1", where, f"vultr_instance.{name} os_id {os_id} is {seen}, not Ubuntu 26.04 ({VULTR_LATEST})"))
        tpl = template_of(stack, body)
        if tpl is None or not tpl.exists():
            problems.append(("BOX-SSH-1", where, f"vultr_instance.{name} has no first-boot template to check"))
        else:
            check_template(where, tpl, problems)
    # Bare metal: Vultr firewall groups do not attach, so the first-boot host
    # firewall is the only inbound guard and must be there.
    for name, body in stack.of_type("vultr_bare_metal_server").items():
        os_id = stack.value(attr(body, "os_id"))
        if os_id != str(VULTR_LATEST):
            seen = VULTR_UBUNTU.get(int(os_id), "an unknown OS") if (os_id or "").isdigit() else "not set"
            problems.append(("BOX-OS-1", where, f"vultr_bare_metal_server.{name} os_id {os_id} is {seen}, not Ubuntu 26.04 ({VULTR_LATEST})"))
        tpl = template_of(stack, body)
        if tpl is None or not tpl.exists():
            problems.append(("BOX-SSH-1", where, f"vultr_bare_metal_server.{name} has no first-boot template to check"))
            continue
        check_template(where, tpl, problems)
        if not re.search(r"hook input[^;]*;\s*policy drop;", tpl.read_text(errors="replace")):
            problems.append(("BOX-FW-8", where, f"vultr_bare_metal_server.{name}: {tpl.name} has no host firewall input chain with policy drop"))
    # Vultr does not enforce empty groups. Match the entire no-port
    # TEST-NET-1 activation rule. Never allow a stack-wide exemption.
    for name, body in stack.of_type("vultr_firewall_rule").items():
        if (stack.path.relative_to(root).as_posix() == "tofu/customers"
                and name in ("reef_move", "staff_stage") and body.split() == [
                    "count", "=", f"length(local.{name})",
                    "firewall_group_id", "=", f"vultr_firewall_group.{name}[0].id",
                    "protocol", "=", '"icmp"', "ip_type", "=", '"v4"',
                    "subnet", "=", '"192.0.2.1"', "subnet_size", "=", "32"]):
            continue
        problems.append(("BOX-FW-5", where, f"vultr_firewall_rule.{name} opens a port"))

    subnets = stack.of_type("google_compute_subnetwork")
    for name, body in stack.of_type("google_compute_instance").items():
        refs = re.findall(r"(?m)^\s*(subnetwork|network)\s*=\s*(.+?)\s*$", body)
        own = [r for k, r in refs if k == "subnetwork" and re.fullmatch(r"google_compute_subnetwork\.([A-Za-z0-9_-]+)\.(id|self_link|name)", r)
               and r.split(".")[1] in subnets]
        if not refs or len(own) != len(refs):
            problems.append(("BOX-FW-6", where, f"google_compute_instance.{name} is not only on a google_compute_subnetwork from this stack"))
        m = re.search(r"(?m)^\s*image\s*=\s*(.+?)\s*$", body)
        image = stack.value(m.group(1)) if m else None
        if image not in GOOGLE_UBUNTU:
            problems.append(("BOX-OS-1", where, f"google_compute_instance.{name} image is {image}, not Ubuntu 26.04 LTS"))
        tpl = template_of(stack, body)
        if tpl is None or not tpl.exists():
            problems.append(("BOX-SSH-1", where, f"google_compute_instance.{name} has no first-boot template to check"))
        else:
            check_template(where, tpl, problems)
    for name, body in stack.of_type("google_compute_firewall").items():
        direction = stack.value(attr(body, "direction")) or "INGRESS"
        if direction != "EGRESS" and re.search(r"(?m)^\s*allow\s*\{", body):
            problems.append(("BOX-FW-7", where, f"google_compute_firewall.{name} allows ingress"))


def check_secrets(root: Path, problems: list) -> None:
    secrets = root / "secrets"
    if secrets.is_dir():
        for path in sorted(secrets.rglob("*")):
            if not path.is_file() or path.name == "README.md" or "age-recipients" in path.parts:
                continue
            text = path.read_text(errors="replace")
            # SOPS metadata: a "sops:" line in YAML, a "sops" key in JSON.
            if "ENC[AES256_GCM" not in text or not re.search(r'(?m)^(sops:|\s*"sops"\s*:)', text):
                problems.append(("BOX-SEC-1", str(path.relative_to(root)), "not encrypted by SOPS"))
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts or ".terraform" in path.parts or not path.is_file():
            continue
        if path.stat().st_size > 2_000_000:
            continue
        if AGE_KEY.search(path.read_text(errors="replace")):
            problems.append(("BOX-SEC-1", str(path.relative_to(root)), "holds an age private key"))


def run(root: Path, today: datetime.date):
    problems, (allowed, expired) = [], exceptions(root, today)
    tofu = root / "tofu"
    dirs = sorted({tf.parent for tf in tofu.rglob("*.tf") if ".terraform" not in tf.parts}) if tofu.is_dir() else []
    for path in dirs:
        check_stack(root, Stack(path), problems)
    check_secrets(root, problems)
    failed = [p for p in problems if (p[0], p[1]) not in allowed]
    used = {(p[0], p[1]) for p in problems}
    unused = [f"BOX-EXC-1 docs/box-exceptions.md: {r} {w} is not needed any more; remove the row" for (r, w) in sorted(allowed - used)]
    return [f"{r} {w}: {m}" for r, w, m in failed] + expired + unused, len(dirs)


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_ROOT
    lines, count = run(root, datetime.date.today())
    for line in lines:
        print(f"FAIL {line}")
    print(f"box-policy: {count} OpenTofu directories read, {len(lines)} problems")
    return 1 if lines else 0


if __name__ == "__main__":
    sys.exit(main())
