#!/usr/bin/env python3
"""Fixed c235hc repair payload; no command-line entry point.

The parent embeds audited BUBBLEWRAP_AUDIT definitions (without its main guard)
first, then these bytes, then main(expected_server_id). Its bounded probe()
runs ordinary openclaw Codex from HOME. No caller selects files or commands.

Provenance: Ubuntu 24.04 apparmor extra-profiles/bwrap-userns-restrict, exact
package-extracted source supplied for this repair; SHA-256 pinned below.
No unload/replacement, global setting change, package change or service action.
After any possible write, failure means uncertain: retain the JSON receipt and
source file for reconciliation, not automatic retry. Reversal is not automatic:
an operator must prove receipt ownership, unchanged source and loaded binary,
and no intervening use/change before a separately admitted removal. Never
unload an unproven policy. Real Ubuntu/AppArmor acceptance remains separate.
"""
import hashlib
import itertools
import json
import os
from pathlib import Path
import pwd
import re
import socket
import selectors
import signal
import stat
import subprocess
import time

PROFILE_SHA256 = "11d39094f044f0cda0febb3ad517b830301da6b2ce929664af09ee9e4dd264f9"
PROFILE = b"""# This profile allows almost everything and only exists to allow
# bwrap to work on a system with user namespace restrictions
# being enforced.
# bwrap is allowed access to user namespaces and capabilities
# within the user namespace, but its children do not have
# capabilities, blocking bwrap from being able to be used to
# arbitrarily by-pass the user namespace restrictions.
#
# Note: the bwrap child is stacked against the bwrap profile due to
# bwraps use of no-new-privs

# disabled by default as it can break some use cases on a system that
# doesn't have or has disable user namespace restrictions for unconfined
# use aa-enforce to enable it

abi <abi/4.0>,

include <tunables/global>

profile bwrap /usr/bin/bwrap flags=(attach_disconnected) {
  allow capability,
  # not allow all, to allow for pix stack
  # sadly we have to allow  m every where to allow children to work under
  # stacking.
  allow file rwlkm /{**,},
  allow network,
  allow unix,
  allow ptrace,
  allow signal,
  allow mqueue,
  allow io_uring,
  allow userns,
  allow mount,
  allow umount,
  allow pivot_root,
  allow dbus,
  allow px /** -> bwrap//&unpriv_bwrap,

  # the local include should not be used without understanding the userns
  # restriction.
  # Site-specific additions and overrides. See local/README for details.
  include if exists <local/bwrap-userns-restrict>
}

profile unpriv_bwrap flags=(attach_disconnected) {
  # not allow all, to allow for pix stack
  allow file rwlkm /{**,},
  allow network,
  allow unix,
  allow ptrace,
  allow signal,
  allow mqueue,
  allow io_uring,
  allow userns,
  allow mount,
  allow umount,
  allow pivot_root,
  allow dbus,

  allow pix /** -> &unpriv_bwrap,

  audit deny capability,

  # the local include should not be used without understanding the userns
  # restriction.
  # Site-specific additions and overrides. See local/README for details.
  include if exists <local/unpriv_bwrap>
}
"""

POLICY = Path("/etc/apparmor.d")
DEST = POLICY / "bwrap-userns-restrict"
SECURITY = Path("/sys/kernel/security/apparmor")
PARSER = "/usr/sbin/apparmor_parser"
GLOBALS = (Path("/proc/sys/kernel/apparmor_restrict_unprivileged_userns"),
           Path("/proc/sys/kernel/unprivileged_userns_clone"))
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
NAMES = {"bwrap", "unpriv_bwrap"}


def require(condition):
    if not condition:
        raise ValueError("precondition")


def read_bounded(path, limit=1048576):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit)
    return data


def trusted(path, directory=False):
    # No symlink or writable ancestor, including the destination parent.
    for node in [*reversed(path.parents), path]:
        st = node.lstat()
        require(st.st_uid == 0 and st.st_gid == 0 and not st.st_mode & 0o022)
        require(stat.S_ISDIR(st.st_mode) if node != path or directory
                else stat.S_ISREG(st.st_mode))
    return path.lstat()


def command(args, data=None, output_limit=4194304, timeout=15):
    # Drain stdout while feeding stdin: compiler output can precede its final
    # input read. Bound allocation before capture, not after communicate().
    require(data is None or isinstance(data, bytes) and len(data) <= 4194304)
    process = subprocess.Popen(args, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               start_new_session=True, env=ENV)
    selector = None
    try:
        captured = bytearray()
        selector = selectors.DefaultSelector()
        deadline = time.monotonic() + timeout
        offset = 0
        os.set_blocking(process.stdout.fileno(), False)
        selector.register(process.stdout, selectors.EVENT_READ)
        if data:
            os.set_blocking(process.stdin.fileno(), False)
            selector.register(process.stdin, selectors.EVENT_WRITE)
        elif data is not None:
            process.stdin.close()
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(args, timeout)
            for key, event in selector.select(remaining):
                if event & selectors.EVENT_READ:
                    chunk = os.read(key.fd, min(65536, output_limit + 1 - len(captured)))
                    if not chunk:
                        selector.unregister(key.fileobj)
                    else:
                        captured.extend(chunk)
                        require(len(captured) <= output_limit)
                else:
                    offset += os.write(key.fd, memoryview(data)[offset:offset + 65536])
                    if offset == len(data):
                        selector.unregister(key.fileobj)
                        process.stdin.close()
        code = process.wait(timeout=max(0, deadline - time.monotonic()))
        if code:
            raise subprocess.CalledProcessError(code, args)
        return bytes(captured)
    except BaseException:
        # Kill the entire session, including children holding pipe ends open.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
        raise
    finally:
        if selector is not None:
            selector.close()
        process.stdout.close()
        if process.stdin is not None:
            process.stdin.close()


def identity(expected_server_id):
    require(os.geteuid() == 0 and os.getegid() == 0 and
            socket.gethostname() == "prod-gw-c235hc-01")
    require(isinstance(expected_server_id, str) and
            re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", expected_server_id))
    require(command(["/usr/bin/cloud-init", "query", "instance_id"]).decode().strip()
            == expected_server_id)
    release = dict(line.split("=", 1) for line in read_bounded(Path("/etc/os-release"))
                   .decode().splitlines() if "=" in line)
    require(release.get("ID", "").strip('"') == "ubuntu" and
            release.get("VERSION_ID", "").strip('"') == "24.04")
    # Require the existing kernel interfaces needed to prove loaded bytes.
    # Never enable them or discover their absence after installing the source.
    for name in ("enabled", "hash_policy", "export_binary"):
        require(read_bounded(Path("/sys/module/apparmor/parameters") / name).strip() == b"Y")
    require((SECURITY / "policy/profiles").is_dir())
    trusted(Path(PARSER))
    st = trusted(Path("/usr/bin/bwrap"))
    require(stat.S_IMODE(st.st_mode) == 0o755)
    require(command(["/usr/bin/dpkg-query", "--search", "/usr/bin/bwrap"]).strip()
            == b"bubblewrap: /usr/bin/bwrap")
    require(not command(["/usr/bin/dpkg", "--verify", "bubblewrap"]).strip())
    require(not command(["/usr/sbin/getcap", "/usr/bin/bwrap"]).strip())
    account = pwd.getpwnam("openclaw")
    require(account.pw_uid != 0 and account.pw_dir.startswith("/home/"))
    # Same login PATH/cwd as the audited ordinary Codex probe. This does not run
    # bwrap with a different sandbox or weaken any ordinary-user restriction.
    ordinary = command(["/usr/bin/sudo", "-n", "-u", "openclaw", "-H", "bash", "-lc",
                        'cd -- "$HOME" && command -v bwrap && '
                        '/usr/bin/id -u && /usr/bin/cat /proc/self/attr/current'])
    require(ordinary.strip() == ("/usr/bin/bwrap\n%d\nunconfined" % account.pw_uid).encode())


def global_state():
    values = tuple(read_bounded(path, 32).strip() for path in GLOBALS)
    require(values == (b"1", b"1"))
    return values


def source_state():
    trusted(POLICY, directory=True)
    if not os.path.lexists(DEST):
        return "absent"
    st = trusted(DEST)
    require(stat.S_IMODE(st.st_mode) == 0o644 and read_bounded(DEST) == PROFILE)
    return "stock"


def includes_state():
    # Check and fingerprint every possible stock include before parser use.
    # The stock ABI/tunables trees may include further files in these trees.
    result = {}
    for root in (POLICY / "abi", POLICY / "tunables"):
        trusted(root, directory=True)
        for directory, dirs, files in os.walk(root, followlinks=False):
            require(len(result) + len(dirs) + len(files) <= 1024)
            for name in dirs:
                trusted(Path(directory) / name, directory=True)
            for name in files:
                path = Path(directory) / name
                trusted(path)
                result[str(path)] = hashlib.sha256(read_bounded(path)).hexdigest()
    require((POLICY / "abi/4.0").is_file() and (POLICY / "tunables/global").is_file())
    local = POLICY / "local"
    if os.path.lexists(local):
        trusted(local, directory=True)
    for name in ("bwrap-userns-restrict", "unpriv_bwrap"):
        path = local / name
        if os.path.lexists(path):
            trusted(path)
            require(read_bounded(path) == b"")
        result[str(path)] = os.path.lexists(path)
    for name in ("disable", "force-complain"):
        root = POLICY / name
        if os.path.lexists(root):
            trusted(root, directory=True)
            entries = list(root.iterdir())
            require(len(entries) <= 1024)
            for entry in entries:
                require("bwrap" not in entry.name and
                        entry.resolve() != DEST and
                        "bwrap" not in str(entry.resolve()))
    return result


def compile_profiles():
    # The parser serializes each named profile separately. On Ubuntu 24.04,
    # each kernel raw_sha256 matches that profile's compiled bytes, NOT the
    # concatenated --stdout output for this two-profile source. Split only our
    # pinned stock bytes; no input chooses sections, profiles or include paths.
    first = PROFILE.index(b"profile bwrap ")
    second = PROFILE.index(b"profile unpriv_bwrap ")
    sections = {"bwrap": PROFILE[:second],
                "unpriv_bwrap": PROFILE[:first] + PROFILE[second:]}
    args = [PARSER, "--skip-cache", "--base=" + str(POLICY), "--skip-kernel-load"]
    require(command([*args, "--names"], PROFILE).decode().splitlines()
            == ["bwrap", "unpriv_bwrap"])
    compiled = {}
    for name, source in sections.items():
        require(command([*args, "--names"], source).decode().splitlines() == [name])
        compiled[name] = command([*args, "--stdout"], source)
        require(bool(compiled[name]))
    # Independently check that splitting did not change the emitted policy.
    require(command([*args, "--stdout"], PROFILE) == b"".join(compiled.values()))
    return compiled


def disjoint_attachment(attachment):
    # A literal prefix before any AARE metacharacter is enough when it already
    # differs from the reviewed executable. Never interpret braces as fnmatch.
    if re.fullmatch(r"[A-Za-z0-9_.+-]+", attachment):
        return attachment not in NAMES
    if not attachment.startswith("/"):
        return False
    prefix = re.match(r"[A-Za-z0-9_./+-]*", attachment).group()
    if "//" in prefix or any(part in (".", "..") for part in prefix.split("/")):
        return False
    return bool(prefix) and not "/usr/bin/bwrap".startswith(prefix)


def trusted_source_tree(source):
    # Validate a small literal include closure before invoking the parser.
    # Unsupported variable/outside paths refuse; no general policy adapter.
    try:
        substage = "loaded_policy_source_closure"
        pending, seen, total = [source], set(), 0
        while pending:
            path = pending.pop()
            if path in seen:
                continue
            substage = "loaded_policy_closure_limit"
            require(len(seen) < 128)
            seen.add(path)
            substage = "loaded_policy_closure_custody"
            trusted(path, directory=path.is_dir())
            if path.is_dir():
                substage = "loaded_policy_closure_directory"
                entries = list(itertools.islice(path.iterdir(), 129))
                require(len(entries) <= 128)
                pending.extend(entries)
                continue
            substage = "loaded_policy_closure_read"
            data = read_bounded(path, 262144)
            total += len(data)
            substage = "loaded_policy_closure_limit"
            require(total <= 4194304)
            substage = "loaded_policy_closure_decode"
            for line in data.decode().splitlines():
                # The pinned stock man source contains this reviewed prose
                # comment. It is not an include; all other closure rules stay
                # strict, including comments in every included source file.
                if (path == source and
                        hashlib.sha256(data).hexdigest() == MAN_SOURCE_SHA256 and
                        line == "  # include the programs that actually parse input data in a non-trivial"):
                    continue
                if line.lstrip().startswith("#"):
                    if not re.match(r"^\s*#\s*include\b", line):
                        continue
                    line = re.sub(r"^(\s*)#\s*include\b", r"\1include", line)
                code = line.split("#", 1)[0]
                # Keywords inside path components are file names, not rules.
                # Bare or inline directive tokens still take the strict parser.
                if not re.search(r"(?<![A-Za-z0-9_./+-])(?:include|abi)(?![A-Za-z0-9_./+-])", code):
                    # Active aliases can change attachment meaning. An include path
                    # named alias is not a rule: validate and visit its file below.
                    substage = "loaded_policy_closure_alias"
                    require(not re.search(r"(?<![A-Za-z0-9_./+-])alias(?![A-Za-z0-9_./+-])", code))
                    continue
                substage = "loaded_policy_closure_syntax"
                match = re.fullmatch(r'\s*(?:#?include\s+(if exists\s+)?|abi\s+)(?:<([^>]+)>|"([^" ]+)")\s*,?\s*(?:#.*)?', line)
                require(match is not None)
                substage = "loaded_policy_closure_path"
                relative = match[2] or match[3]
                require(re.fullmatch(r"[A-Za-z0-9_./+-]+", relative) and
                        not relative.startswith("/") and ".." not in Path(relative).parts)
                included = POLICY / relative
                if match[1] and not os.path.lexists(included):
                    parent = included.parent
                    while not os.path.lexists(parent):
                        parent = parent.parent
                    substage = "loaded_policy_closure_optional_custody"
                    trusted(parent, directory=True)
                    continue
                pending.append(included)
    except Exception:
        raise PolicyInspectionFailure(substage) from None


class PolicyInspectionFailure(ValueError):
    """Only fixed call-site substages cross the receipt boundary."""
    def __init__(self, stage):
        self.stage = stage
        super().__init__("policy inspection refused")


# Ubuntu Noble man-db 2.12.0-4build2's unmodified usr.bin.man conffile.
# Only these exact reviewed bytes have fixed section/attachment semantics.
MAN_SOURCE_SHA256 = "6411519f3019def6856034162aab6bec49c125b542f2be0dcdab5a59b18e3da1"
MAN_NAMES = ("/usr/bin/man", "man_filter", "man_groff")


def compile_stock_man(data, args, names):
    # No arbitrary policy splitter: the digest fixes every header and boundary.
    require(hashlib.sha256(data).hexdigest() == MAN_SOURCE_SHA256)
    require(names == list(MAN_NAMES))
    lines = data.splitlines(keepends=True)
    require(len(lines) == 113)
    preamble = b"".join(lines[:4])
    sections = {"/usr/bin/man": preamble + b"".join(lines[4:55]),
                "man_groff": preamble + b"".join(lines[55:85]),
                "man_filter": preamble + b"".join(lines[85:])}
    compiled = {}
    for profile in MAN_NAMES:
        require(command([*args, "--names"], sections[profile]).decode().splitlines()
                == [profile])
        compiled[profile] = command([*args, "--stdout"], sections[profile])
        require(bool(compiled[profile]))
    # Parser order differs from declaration order. Prove nothing was omitted,
    # added or changed by splitting, including profiles introduced by includes.
    complete = command([*args, "--stdout"], data)
    require(complete == b"".join(compiled[profile] for profile in MAN_NAMES))
    return compiled, complete


COMPLETE_STRUCTURE_STAGES = frozenset((
    "loaded_policy_complete_structure_decode",
    "loaded_policy_complete_structure_directive",
    "loaded_policy_complete_structure_charset",
    "loaded_policy_complete_structure_escape",
    "loaded_policy_complete_structure_quote",
    "loaded_policy_complete_structure_tokens",
    "loaded_policy_complete_structure_pattern",
    "loaded_policy_complete_structure_header",
    "loaded_policy_complete_structure_header_flags",
    "loaded_policy_complete_structure_header_continuation",
    "loaded_policy_complete_structure_header_compact",
    "loaded_policy_complete_structure_header_condition",
    "loaded_policy_complete_structure_header_assignment",
    "loaded_policy_complete_structure_name",
    "loaded_policy_complete_structure_attachment",
    "loaded_policy_complete_structure_body_abi",
    "loaded_policy_complete_structure_body_construct",
    "loaded_policy_complete_structure_body_terminator",
    "loaded_policy_complete_structure_body_brace",
    "loaded_policy_complete_structure_duplicate",
    "loaded_policy_complete_structure_limit",
    "loaded_policy_complete_structure_end",
))


def structure_require(condition, stage):
    if not condition:
        raise PolicyInspectionFailure(
            stage if stage in COMPLETE_STRUCTURE_STAGES else "loaded_policy_complete_structure")


def proof_line(line):
    # Comments start only outside quotes; no continuations or escapes.
    structure_require(all(c == "\t" or 32 <= ord(c) <= 126 for c in line),
                      "loaded_policy_complete_structure_charset")
    quoted = False
    for i, char in enumerate(line):
        structure_require(char != "\\",
                          "loaded_policy_complete_structure_escape")
        if char == '"':
            quoted = not quoted
        elif char == "#" and not quoted:
            return line[:i].strip()
    structure_require(not quoted,
                      "loaded_policy_complete_structure_quote")
    return line.strip()


def proof_tokens(line):
    tokens = re.findall(r'"[^"\n]*"|[^\s"]+', line)
    structure_require("".join(tokens) == re.sub(r"\s+", "", line),
                      "loaded_policy_complete_structure_tokens")
    return tokens


def proof_pattern(token):
    # Balanced path/AARE/variable tokens, never structural blocks.
    if token.startswith('"'):
        structure_require(token.endswith('"'),
                          "loaded_policy_complete_structure_quote")
        token = token[1:-1]
    structure_require(bool(token) and re.fullmatch(r"[A-Za-z0-9_./+*,?\[\]!^{}@:-]+", token),
                      "loaded_policy_complete_structure_pattern")
    depth, i = 0, 0
    while i < len(token):
        if token.startswith("@{", i):
            end = token.find("}", i + 2)
            structure_require(end != -1 and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token[i + 2:end]),
                              "loaded_policy_complete_structure_pattern")
            i = end + 1
            continue
        if token[i] == "{":
            depth += 1
            structure_require(depth <= 32,
                              "loaded_policy_complete_structure_pattern")
        elif token[i] == "}":
            depth -= 1
            structure_require(depth >= 0,
                              "loaded_policy_complete_structure_pattern")
        i += 1
    structure_require(depth == 0,
                      "loaded_policy_complete_structure_pattern")


def unsupported_header_stage(line):
    # Shape diagnostics only. Never feed this result back into acceptance.
    stage = "loaded_policy_complete_structure_header"
    if len(line) > 4096:
        return stage
    visible = re.sub(r'"[^"\n]*"', '""', line)
    if re.match(r'^@\{[A-Za-z_][A-Za-z0-9_]*\}\s*\+?=', visible):
        return stage + "_assignment"
    if not re.match(r'^(?:profile\s+|/)', visible):
        return stage
    if re.search(r'(?:^|\s)xattrs\s*=', visible):
        return stage + "_condition"
    if re.search(r'(?:^|\s)\{\s*\S', visible):
        return stage + "_compact"
    if "{" not in visible:
        return stage + "_continuation"
    if re.search(r'(?:\bflags\s*=\s*|\s)\([^()]*\)\s*\{$', visible):
        return stage + "_flags"
    return stage


def complete_source_map(expanded):
    # Restricted grammar, not a semantic parser. Compile the complete source
    # afterwards to check real AppArmor semantics, without loading any policy.
    inventory, inside, started = {}, False, False
    literal = r'/[A-Za-z0-9_./+-]+'
    simple = r'[A-Za-z0-9_][A-Za-z0-9_.+-]*'
    atom = r'(?:"[^"\n]+"|(?!flags=)[^\s"{}]+)'
    header = re.compile(r'(?:(profile)\s+)?(' + atom + r')'
                        r'(?:\s+(' + atom + r'))?'
                        r'(?:\s+flags=\((attach_disconnected)\))?\s+\{')
    try:
        lines = expanded.decode().splitlines()
    except UnicodeDecodeError:
        raise PolicyInspectionFailure("loaded_policy_complete_structure_decode") from None
    for raw in lines:
        # Leftover directives must not disappear as ordinary comments.
        structure_require(not re.match(r'\s*#?\s*include\b', raw),
                          "loaded_policy_complete_structure_directive")
        line = proof_line(raw)
        if not line:
            continue
        if not inside:
            if not started and re.fullmatch(r'abi\s+<abi/[A-Za-z0-9_.+-]+>\s*,', line):
                continue
            assignment = re.fullmatch(r'@\{[A-Za-z_][A-Za-z0-9_]*\}\s*\+?=\s*(.+)', line)
            if not started and assignment:
                for token in proof_tokens(assignment[1]):
                    proof_pattern(token)
                continue
            match = header.fullmatch(line)
            if match is None:
                raise PolicyInspectionFailure(unsupported_header_stage(line))
            keyword, name, attachment, flags = match.groups()
            name = name.strip('"')
            attachment = attachment.strip('"') if attachment else None
            structure_require(re.fullmatch(simple, name) or re.fullmatch(literal, name),
                              "loaded_policy_complete_structure_name")
            structure_require('//' not in name,
                              "loaded_policy_complete_structure_name")
            if not keyword:
                structure_require(name.startswith('/') and attachment is None,
                                  "loaded_policy_complete_structure_attachment")
            if name.startswith('/'):
                structure_require(attachment is None,
                                  "loaded_policy_complete_structure_attachment")
                attachment = name
            if attachment is not None:
                structure_require(re.fullmatch(literal, attachment) and '//' not in attachment and
                        os.path.normpath(attachment) == attachment and
                        all(part not in ('.', '..') for part in attachment.split('/')),
                                  "loaded_policy_complete_structure_attachment")
            structure_require(name not in inventory,
                              "loaded_policy_complete_structure_duplicate")
            inventory[name] = attachment
            structure_require(len(inventory) <= 256,
                              "loaded_policy_complete_structure_limit")
            inside, started = True, True
        elif line == '}':
            inside = False
        else:
            # ABI already refuses below; this branch only distinguishes its label.
            if re.match(r'abi\b', line):
                raise PolicyInspectionFailure("loaded_policy_complete_structure_body_abi")
            # No nested profiles/hats, namespaces, conditions or qualifier blocks.
            structure_require(not re.match(r'(?:profile|hat|namespace|if|else|alias|abi|include)\b|\^|@\{[^}]+\}\s*\+?=', line),
                              "loaded_policy_complete_structure_body_construct")
            structure_require(line.endswith(','),
                              "loaded_policy_complete_structure_body_terminator")
            for token in proof_tokens(line):
                if '{' in token or '}' in token:
                    value = token.rstrip(',')
                    structure_require(value.strip('"').startswith(('/', '@{')),
                                      "loaded_policy_complete_structure_body_brace")
                    proof_pattern(value)
    structure_require(not inside and bool(inventory),
                      "loaded_policy_complete_structure_end")
    return inventory


def prove_complete_source(data, args, names, name, digest):
    try:
        substage = "loaded_policy_complete_inventory"
        require(len(names) > 1 and len(names) == len(set(names)))
        substage = "loaded_policy_complete_member"
        require(names.count(name) == 1)
        substage = "loaded_policy_complete_preprocess"
        expanded = command([*args, "--preprocess"], data)
        require(bool(expanded))
        substage = "loaded_policy_complete_structure"
        inventory = complete_source_map(expanded)
        substage = "loaded_policy_complete_inventory"
        expanded_names = command([*args, "--names"], expanded).decode().splitlines()
        require(len(expanded_names) == len(set(expanded_names)) and
                set(names) == set(expanded_names) == set(inventory))
        substage = "loaded_policy_complete_binding"
        require(name in inventory and not NAMES.intersection(inventory) and
                all(attachment != "/usr/bin/bwrap" for attachment in inventory.values()))
        substage = "loaded_policy_complete_equivalence"
        original_binary = command([*args, "--stdout"], data)
        expanded_binary = command([*args, "--stdout"], expanded)
        require(bool(original_binary) and original_binary == expanded_binary)
        substage = "loaded_policy_complete_hash"
        require(hashlib.sha256(original_binary).hexdigest() == digest)
    except Exception as error:
        # A nested exception must not inject target text into the fixed receipt.
        if (isinstance(error, PolicyInspectionFailure) and type(error.stage) is str and
                error.stage in COMPLETE_STRUCTURE_STAGES):
            substage = error.stage
        raise PolicyInspectionFailure(substage) from None


def prove_unknown_attachment(name, digest):
    # Prove opaque attachments from trusted compiled source, not membership.
    # Multi-profile groups need a complete structural map and buffer hash.
    try:
        substage = "loaded_policy_source_scan"
        entries = list(itertools.islice(POLICY.iterdir(), 257))
        require(len(entries) <= 256)
        total = 0
        for source in sorted(entries):
            st = source.lstat()
            if (source.name.startswith(".") or not stat.S_ISREG(st.st_mode) or
                    st.st_uid != 0 or st.st_gid != 0 or st.st_mode & 0o022 or st.st_size > 262144):
                continue
            # Our fixed source cannot declare an unrelated profile. Its own
            # hash/sections are checked separately; do not rediscover it here.
            if source == DEST:
                continue
            trusted(source)
            data = read_bounded(source, 262144)
            total += len(data)
            require(total <= 4194304)
            try:
                text = data.decode()
            except UnicodeDecodeError:
                continue
            token = r'(?:"' + re.escape(name) + r'"|' + re.escape(name) + r')'
            header = re.search(r'^\s*profile\s+' + token +
                               r'\s+("/[^"\n]+"|/[^\s]+)(?:\s+flags=\([^)]*\))?\s*\{',
                               text, re.M)
            # The pinned file has one disjoint path attachment and two named
            # helpers with no attachment. A generic header cannot prove helpers.
            stock_man = (name in MAN_NAMES and
                         hashlib.sha256(data).hexdigest() == MAN_SOURCE_SHA256)
            # Discovery is not attribution. Multi-profile candidates can
            # introduce the requested helper or attachment through includes.
            attachment = ("/usr/bin/man" if stock_man else
                          header[1].strip('"') if header else
                          name if name.startswith("/") and re.search(
                              r'^\s*(?:profile\s+)?' + token +
                              r'(?:\s+flags=\([^)]*\))?\s*\{', text, re.M) else None)
            if attachment is None and not (re.search(
                    r'^\s*profile\s+' + token + r'(?:\s|$)', text, re.M) or
                    re.search(r'^\s*#?\s*include\b', text, re.M)):
                continue
            substage = "loaded_policy_source_closure"
            trusted_source_tree(source)
            args = [PARSER, "--skip-cache", "--base=" + str(POLICY), "--skip-kernel-load"]
            substage = "loaded_policy_source_names_command"
            names_output = command([*args, "--names"], data)
            substage = "loaded_policy_source_names_decode"
            names = names_output.decode().splitlines()
            substage = "loaded_policy_source_names_count"
            if stock_man:
                substage = "loaded_policy_source_names_stock_inventory"
                require(names == list(MAN_NAMES))
                substage = "loaded_policy_source_hash"
                sections, complete = compile_stock_man(data, args, names)
                # raw_sha256 hashes the original load buffer: one section or
                # the complete source. Both are proved byte-for-byte, with
                # every attachment fixed and disjoint. No other section hash.
                require(digest in (hashlib.sha256(sections[name]).hexdigest(),
                                   hashlib.sha256(complete).hexdigest()))
                return
            elif len(names) > 1:
                # An include is discovery only. A unique inventory without
                # the requested identity cannot prove this row; keep looking.
                # A lexical target declaration with conflicting parser output
                # remains a refusal, not a fallback to another candidate.
                if (name not in names and len(names) == len(set(names)) and
                        attachment is None and not re.search(
                            r'^\s*profile\s+' + token + r'(?:\s|$)', text, re.M)):
                    continue
                prove_complete_source(data, args, names, name, digest)
                return
            else:
                # Preserve singleton proof; names alone cannot authorize helpers.
                if attachment is None:
                    continue
                substage = "loaded_policy_attachment"
                require(disjoint_attachment(attachment))
                substage = "loaded_policy_source_names_empty"
                require(len(names) == 1)
                substage = "loaded_policy_source_names_mismatch"
                require(names == [name])
                substage = "loaded_policy_source_hash"
                compiled = command([*args, "--stdout"], data)
            require(bool(compiled) and hashlib.sha256(compiled).hexdigest() == digest)
            return
        substage = "loaded_policy_source_missing"
        raise ValueError("precondition")
    except PolicyInspectionFailure:
        raise
    except Exception:
        raise PolicyInspectionFailure(substage) from None


def preflight_probe(receipt):
    # One ordinary bounded probe, one fresh bounded journal read. These records
    # are internal evidence only; no raw journal field enters the receipt.
    start = time.time_ns() // 1000
    code, status = probe()
    end = time.time_ns() // 1000
    receipt["probe_status"] = status if status in ("ok", "loopback_setup_denied") else "failed"
    require(0 <= end - start <= 65000000)
    require(isinstance(code, int) and code != 0 and status == "loopback_setup_denied")

    def stamp(value):
        return "@%d.%06d" % divmod(value, 1000000)

    raw = command(["/usr/bin/journalctl", "-q", "-k", "-b", "--no-pager",
                   "--since=" + stamp(start), "--until=" + stamp(end), "-n", "129",
                   "--output=json", "--output-fields=MESSAGE,__REALTIME_TIMESTAMP"],
                  output_limit=131072, timeout=5)
    lines = raw.splitlines()
    require(len(lines) <= 128)
    relevant = False
    for line in lines:
        record = json.loads(line)
        timestamp = int(record["__REALTIME_TIMESTAMP"])
        require(start <= timestamp <= end)
        message = record.get("MESSAGE")
        require(isinstance(message, str))
        fields = {}
        # Reject duplicate fields rather than let a later value mask a mismatch.
        for key, quoted, plain in re.findall(r'\b([a-z_]+)=(?:"([^"\n]*)"|([^\s]+))', message):
            require(key not in fields)
            fields[key] = quoted or plain
        if (fields.get("apparmor") == "DENIED" and fields.get("comm") == "bwrap" and
                fields.get("profile") in ("unconfined", "unprivileged_userns") and
                (fields.get("operation") == "userns_create" or
                 fields.get("operation") == "capable" and fields.get("capname") == "net_admin" and
                 fields.get("capability") == "12")):
            relevant = True
    require(relevant)
    return code, status


def loaded_state(compiled_digests):
    # A per-profile raw hash proves the corresponding compiled bytes. Names,
    # modes and even matching source alone do not establish loaded provenance.
    try:
        substage = "loaded_policy_metadata"
        listing = read_bounded(SECURITY / "profiles").decode().splitlines()
        rows = {}
        for path in (SECURITY / "policy/profiles").rglob("name"):
            substage = "loaded_policy_limit"
            require(len(rows) < 4096)
            substage = "loaded_policy_metadata"
            name = read_bounded(path, 4096).decode().strip()
            mode = read_bounded(path.parent / "mode", 128).decode().strip()
            attach = read_bounded(path.parent / "attach", 4096).decode().strip()
            substage = "loaded_policy_duplicate_name"
            require(name not in rows)
            rows[name] = mode
            if name in NAMES:
                substage = "loaded_policy_stock_conflict"
                require(mode == "enforce" and
                        attach in (("/usr/bin/bwrap", "<unknown>") if name == "bwrap"
                                   else ("unpriv_bwrap",)))
                substage = "loaded_policy_stock_hash"
                require(read_bounded(path.parent / "raw_sha256", 128).decode().strip()
                        == compiled_digests[name])
            else:
                if attach == "<unknown>":
                    substage = "loaded_policy_metadata"
                    digest = read_bounded(path.parent / "raw_sha256", 128).decode().strip()
                    require(re.fullmatch(r"[0-9a-f]{64}", digest))
                    prove_unknown_attachment(name, digest)
                else:
                    substage = "loaded_policy_attachment"
                    require(disjoint_attachment(attach))
        substage = "loaded_policy_listing"
        require(sorted(listing) == sorted(name + " (" + mode + ")" for name, mode in rows.items()))
        present = NAMES.intersection(rows)
        substage = "loaded_policy_partial_stock"
        require(not present or present == NAMES)
        return "stock_loaded" if present else "unprofiled"
    except PolicyInspectionFailure:
        raise
    except Exception:
        raise PolicyInspectionFailure(substage) from None


def main(expected_server_id):
    receipt = {"status": "refused", "profile_sha256": PROFILE_SHA256,
               "prestate": "unknown", "created": False, "probe_status": "not_run", "stage": "identity"}
    effect_possible = False
    try:
        require(hashlib.sha256(PROFILE).hexdigest() == PROFILE_SHA256)
        require(callable(globals().get("probe")))
        identity(expected_server_id)
        receipt["stage"] = "namespace_settings"
        before_globals = global_state()
        receipt["stage"] = "source_custody"
        before_source = source_state()
        receipt["stage"] = "include_custody"
        before_includes = includes_state()
        receipt["stage"] = "compile"
        compiled = compile_profiles()
        digests = {name: hashlib.sha256(data).hexdigest() for name, data in compiled.items()}
        receipt["stage"] = "loaded_policy"
        before_loaded = loaded_state(digests)
        receipt["prestate"] = before_source + "/" + before_loaded
        receipt["stage"] = "probe_evidence"
        code, status = probe() if before_loaded == "stock_loaded" else preflight_probe(receipt)
        receipt["probe_status"] = status if status in ("ok", "loopback_setup_denied") else "failed"
        if before_loaded == "stock_loaded":
            require(before_source == "stock" and code == 0 and status == "ok")
        else:
            require(isinstance(code, int) and code != 0 and status == "loopback_setup_denied")
        # Recheck mutable evidence immediately before any write/load. Exclusive
        # parent job ownership is still required; this is not a system lock.
        receipt["stage"] = "recheck"
        require(global_state() == before_globals and source_state() == before_source)
        require(includes_state() == before_includes and loaded_state(digests) == before_loaded)
        if before_loaded == "unprofiled":
            if before_source == "absent":
                receipt["stage"] = "create_source"
                fd = os.open(DEST, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                effect_possible = receipt["created"] = True
                with os.fdopen(fd, "wb") as stream:
                    stream.write(PROFILE)
                    stream.flush()
                    os.fchmod(stream.fileno(), 0o644)
                    os.fsync(stream.fileno())
            effect_possible = True
            # Add only; never replace. Each input is one verified profile's
            # compiled bytes, the exact unit hashed by kernel raw_sha256.
            # A partial add is uncertain; never unload or retry it here.
            # The non-attaching child comes first. A failed second add must not
            # leave /usr/bin/bwrap attached to an incomplete profile set.
            for name in ("unpriv_bwrap", "bwrap"):
                receipt["stage"] = "load_child" if name == "unpriv_bwrap" else "load_parent"
                command([PARSER, "--skip-cache", "--add", "--binary"], compiled[name])
        receipt["stage"] = "verify_policy"
        require(source_state() == "stock" and includes_state() == before_includes)
        require(loaded_state(digests) == "stock_loaded" and global_state() == before_globals)
        if before_loaded == "unprofiled":
            receipt["stage"] = "verify_probe"
            code, status = probe()
            receipt["probe_status"] = "ok" if code == 0 and status == "ok" else "failed"
        require(receipt["probe_status"] == "ok")
        require(global_state() == before_globals and source_state() == "stock")
        require(includes_state() == before_includes and loaded_state(digests) == "stock_loaded")
        receipt["stage"] = "complete"
        receipt["status"] = "ok"
    except Exception as error:
        if isinstance(error, PolicyInspectionFailure):
            receipt["stage"] = error.stage
        # Fixed output even for an unexpected failure; never expose raw paths
        # or command output and never retry a possibly effective load.
        receipt["status"] = "uncertain" if effect_possible else "refused"
    print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["status"] == "ok" else 1
