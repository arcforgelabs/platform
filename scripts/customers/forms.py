#!/usr/bin/env python3
"""The form versions of customer files: the code and data contract (#1306 step 7c).

    python3 -I scripts/customers/forms.py check [folder]   every file has a form this code accepts
    python3 -I scripts/customers/forms.py current          print the form this code writes

Each customer file names its form on one top-level line, `form: <n>`. The code
at a commit accepts two forms: the current one (CURRENT) and the one before
it. A file with no form line is form 0, the form of the files from before
this contract. Its fields are the same as form 1.

This module is the one home of the list. The CI check, the order runner and
platform-customer-gateway read it from the code checkout of the commit they
run, so the list always belongs to that code commit. A tool refuses a data
file whose form the code commit does not accept: that code and data pair is
not supported (docs/code-data-contract.md).

Plain data only: no YAML library, no network, no secret. check() validates
fields and nesting against customers/README.md and the runner/role consumers,
including strings decoded from quotes, before any file reaches Ansible.
Unsupported YAML syntax fails closed: objects/tags, aliases, merge keys and
block or multiline scalars are not customer data.
"""
import datetime
import json
import os
import pathlib
import re
import sys

CURRENT = 1
ACCEPTED = (CURRENT, CURRENT - 1)
LINE = re.compile(r"form:\s*([0-9]+)\s*(#.*)?")


class Unsupported(ValueError):
    """The data file's form is not one that this code commit accepts."""


def form_of(text: str) -> int:
    """The form of one customer file: its one top-level form line, or 0."""
    found = [line for line in text.splitlines() if line.startswith("form:")]
    if not found:
        return 0
    if len(found) > 1:
        raise Unsupported("the customer file has more than one form line")
    m = LINE.fullmatch(found[0].rstrip())
    if not m or (m.group(1) != "0" and m.group(1).startswith("0")):
        raise Unsupported("the customer file has an invalid form line")
    if m.group(1) == "0":
        raise Unsupported("form 0 is the file with no form line; do not write it")
    return int(m.group(1))


# Deliberately a data-only YAML subset, not a YAML constructor. Customer files
# use block maps/lists, single-line scalars and flow scalar lists/empty maps.
# Keep this stdlib-only: the data CI and installed callers run with python -I.
# Reject unsupported syntax rather than guessing what Ansible will deserialize.
MAX_TEXT = 256 * 1024
ACCOUNT = r"c[0-9abcdefghjkmnpqrstvwxyz]{5}"
BOX = r"[bc][0-9abcdefghjkmnpqrstvwxyz]{5}"
EMAIL = r"[a-z0-9][a-z0-9._+-]*@[a-z0-9]+(?:[.-][a-z0-9]+)*[.][a-z]{2,}"
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
FLAGS = set("desktop google_ipv4 meeting_capture deploy_lane box_status box_stats hubspot bitwarden hooks_host console_listed".split())
BOX_FIELDS = FLAGS | set("agent_name instance backup_prefix support_access model_default build plan wallpaper access order grant phone archive restore_generation".split())
ACCOUNT_FIELDS = set("form id display_name legal_name login staff support_email boxes removed".split())
BUILDS = ("standard", "team-server", "team-cloud")
PLANS = ("vx1-g-2c-8g-120s", "vx1-m-2c-16g-120s",
         "vx1-g-4c-16g-240s", "vx1-m-4c-32g-240s")


def refuse(path, problem):
    # Paths contain only schema keys / checked IDs, never customer values.
    raise Unsupported(f"{path}: {problem}")


def plain_string(value, path):
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        refuse(path, "expected a nonempty string of at most 512 characters")
    if (any(ord(c) < 32 or ord(c) == 127 for c in value)
            or any(s in value for s in ("{{", "}}", "{%", "%}", "{#", "#}"))):
        refuse(path, "control characters and template expressions are not data")
    return value


def pattern(value, regex, path):
    if not re.fullmatch(regex, plain_string(value, path)):
        refuse(path, "invalid value")


def _uncomment(line):
    quote = None
    i = 0
    while i < len(line):
        c = line[i]
        if quote:
            if quote == '"' and c == "\\":
                i += 2
                continue
            if c == quote:
                if quote == "'" and i + 1 < len(line) and line[i + 1] == "'":
                    i += 2
                    continue
                quote = None
        elif c in ("'", '"') and (i == 0 or line[i - 1] in " :[,"):
            quote = c
        elif c == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i].rstrip()
        i += 1
    if quote:
        refuse("customer", "unterminated or multiline quoted scalar")
    return line.rstrip()


def _scalar(raw):
    if raw == "{}":
        return {}
    if raw.startswith("[") and raw.endswith("]"):
        # Lists of scalars only; a quote-aware split preserves commas in strings.
        parts, start, quote, i = [], 1, None, 1
        while i < len(raw) - 1:
            c = raw[i]
            if quote:
                if quote == '"' and c == "\\":
                    i += 2
                    continue
                if c == quote:
                    if quote == "'" and i + 1 < len(raw) - 1 and raw[i + 1] == "'":
                        i += 2
                        continue
                    quote = None
            elif c in ("'", '"') and not raw[start:i].strip():
                quote = c
            elif c == ",":
                parts.append(raw[start:i].strip())
                start = i + 1
            i += 1
        tail = raw[start:-1].strip()
        if tail:
            parts.append(tail)
        elif parts:
            refuse("customer", "empty flow list item")
        if quote or any(not p or p.startswith(("[", "{")) for p in parts):
            refuse("customer", "expected a list of scalars")
        return [_scalar(p) for p in parts]
    if raw.startswith('"'):
        try:
            value = json.loads(raw)
        except ValueError:
            refuse("customer", "invalid quoted scalar")
        if not isinstance(value, str):
            refuse("customer", "expected quoted text")
        return plain_string(value, "customer")
    if raw.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", raw):
            refuse("customer", "invalid quoted scalar")
        return plain_string(raw[1:-1].replace("''", "'"), "customer")
    if raw in ("true", "false"):
        return raw == "true"
    if re.fullmatch(r"0|[1-9][0-9]*", raw):
        if len(raw) > 9:
            refuse("customer", "integer is too large")
        return int(raw)
    # No tags (!unsafe included), objects, aliases, merge keys, block scalars,
    # flow maps or implicit YAML booleans/nulls/numbers. Values are never eval'd.
    if (not raw or raw[0] in "!&*|>{[%@`" or ": " in raw
            or raw.startswith(("- ", "? ", ": ")) or raw in ("---", "...")
            or raw.lower() in ("null", "~", "yes", "no", "on", "off", "true", "false")
            or (not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T00:00:00Z)?", raw)
                and re.fullmatch(r"[-+]?(?:[0-9][0-9_.eE+-]*|0[xXoObB][0-9a-fA-F]+)", raw))):
        refuse("customer", "unsupported YAML scalar syntax; quote strings explicitly")
    return plain_string(raw, "customer")


def parse(text: str) -> dict:
    """Read the documented data-only subset without YAML objects or evaluation."""
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        refuse("customer", "file is too large or not text")
    lines = []
    for number, line in enumerate(text.splitlines(), 1):
        if any(ord(c) < 32 or ord(c) == 127 for c in line):
            refuse("customer", f"control character on line {number}")
        line = _uncomment(line)
        if not line:
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent > 16 or indent % 2:
            refuse("customer", f"invalid indentation on line {number}")
        lines.append((indent, line[indent:]))
    if not lines or lines[0][0]:
        refuse("customer", "expected a top-level mapping")

    def block(index, indent):
        sequence = lines[index][1].startswith("- ")
        out = [] if sequence else {}
        while index < len(lines) and lines[index][0] == indent:
            _, content = lines[index]
            if sequence:
                if not content.startswith("- "):
                    refuse("customer", "mixed map and list")
                out.append(_scalar(content[2:].strip()))
                index += 1
            else:
                match = re.fullmatch(r"([a-z][a-z0-9_]*):(?: +(.*))?", content)
                if not match:
                    refuse("customer", "expected an unquoted field name and colon")
                key, raw = match.groups()
                if key in out:
                    refuse("customer", "duplicate mapping key")
                index += 1
                if raw is None or not raw.strip():
                    if index == len(lines) or lines[index][0] != indent + 2:
                        refuse("customer", "empty value; use {} or [] explicitly")
                    out[key], index = block(index, indent + 2)
                else:
                    out[key] = _scalar(raw.strip())
            if index < len(lines) and lines[index][0] > indent:
                refuse("customer", "unexpected nested value")
        return out, index

    data, end = block(0, 0)
    if end != len(lines) or not isinstance(data, dict):
        refuse("customer", "expected one mapping document")
    return data


def mapping(value, allowed, required, path):
    if not isinstance(value, dict):
        refuse(path, "expected a mapping")
    if set(value) - allowed:
        refuse(path, "unsupported field")
    if required - set(value):
        refuse(path, "missing required field")


def emails(value, path):
    if not isinstance(value, list):
        refuse(path, "expected a list of email addresses")
    for email in value:
        pattern(email, EMAIL, path)


def box_fields(data, path):
    for key, value in data.items():
        p = f"{path}.{key}"
        if key in FLAGS:
            if type(value) is not bool:
                refuse(p, "expected true or false")
        elif key == "instance":
            pattern(value, r"[0-9]{2}", p)
        elif key == "backup_prefix":
            # A single object-store folder, not an absolute/relative host path.
            pattern(value, r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", p)
        elif key in ("order", "grant", "archive", "restore_generation"):
            pattern(value, UUID, p)
        elif key == "support_access":
            mapping(value, {"until", "granted_by", "record"}, {"until", "granted_by", "record"}, p)
            pattern(value["until"], r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T00:00:00Z)?", p + ".until")
            try:
                datetime.date.fromisoformat(value["until"][:10])
            except ValueError:
                refuse(p + ".until", "invalid calendar date")
            plain_string(value["granted_by"], p + ".granted_by")
            pattern(value["record"], r"#[0-9]+", p + ".record")
        elif key == "phone":
            mapping(value, {"number", "bundle", "address"}, set(), p)
            for name, item in value.items():
                pattern(item, {"number": r"\+61[2378][0-9]{8}", "bundle": r"BU[0-9a-f]{32}",
                               "address": r"AD[0-9a-f]{32}"}[name], p + "." + name)
            if "number" in value and not {"bundle", "address"} <= set(value):
                refuse(p, "number requires bundle and address")
        elif key in ("build", "plan", "model_default", "wallpaper", "access"):
            choices = {"build": BUILDS, "plan": PLANS, "model_default": ("own", "plan"),
                       "wallpaper": ("water", "forest", "pines", "mountain"), "access": ("limited",)}[key]
            if not isinstance(value, str) or value not in choices:
                refuse(p, "unsupported value")
        elif key == "agent_name":
            plain_string(value, p)
    if "plan" in data and data.get("build", "standard") != "team-cloud":
        refuse(path + ".plan", "only a team-cloud box has a plan")
    if ({"archive", "restore_generation"} & set(data)
            and (data.get("build") != "team-server" or "order" not in data)):
        refuse(path + ".archive", "requires a paid team-server box")
    if "order" in data and "grant" in data:
        refuse(path, "order and grant are mutually exclusive")


def validate(data: dict) -> None:
    """Validate supported customer fields and their exact nesting/types."""
    mapping(data, ACCOUNT_FIELDS | BOX_FIELDS, {"id", "login", "support_email"}, "customer")
    pattern(data["id"], ACCOUNT, "customer.id")
    if data["login"] not in ("arcforge", "email_code"):
        refuse("customer.login", "unsupported login")
    pattern(data["support_email"], EMAIL, "customer.support_email")
    if "form" in data and (type(data["form"]) is not int or data["form"] not in ACCEPTED or data["form"] == 0):
        refuse("customer.form", "invalid form")
    for key in ("display_name", "legal_name"):
        if key in data:
            plain_string(data[key], "customer." + key)
    if data["login"] == "arcforge" and "staff" in data:
        refuse("customer.staff", "arcforge users come from Keycloak, not customer data")
    if data["login"] == "email_code":
        mapping(data.get("staff"), {"emails", "email_domain"}, set(), "customer.staff")
        if len(data["staff"]) != 1:
            refuse("customer.staff", "give emails or email_domain")
        if "emails" in data["staff"]:
            emails(data["staff"]["emails"], "customer.staff.emails")
        else:
            pattern(data["staff"]["email_domain"], r"[a-z0-9]+(?:[.-][a-z0-9]+)*[.][a-z]{2,}", "customer.staff.email_domain")
    if "boxes" not in data:
        if "removed" in data or "agent_name" not in data:
            refuse("customer", "a single box requires agent_name and no removed map")
        box_fields(data, "customer")
        if "access" in data and data["login"] != "arcforge":
            refuse("customer.access", "requires arcforge login")
        return
    if set(data) & BOX_FIELDS:
        refuse("customer", "box fields belong under boxes in a multi-box file")
    used = set()
    for section in ("boxes", "removed"):
        entries = data.get(section, {})
        if not isinstance(entries, dict):
            refuse("customer." + section, "expected a mapping")
        for box, entry in entries.items():
            pattern(box, BOX, "customer." + section)
            if box.startswith("c") and box != data["id"]:
                refuse("customer." + section, "account box ID must match id")
            if box in used:
                refuse("customer", "a box cannot be both live and removed")
            used.add(box)
            path = f"customer.{section}.{box}"
            if section == "boxes":
                mapping(entry, BOX_FIELDS, {"agent_name"}, path)
                box_fields(entry, path)
                if "access" in entry and data["login"] != "arcforge":
                    refuse(path + ".access", "requires arcforge login")
            else:
                mapping(entry, {"order", "grant", "removal", "build"}, {"removal"}, path)
                if ("order" in entry) == ("grant" in entry):
                    refuse(path, "one order or grant is required")
                pattern(entry["removal"], UUID, path + ".removal")
                box_fields(entry, path)


def check(text: str) -> int:
    """Return the form integer only after validating the complete customer data.

    Unsupported (a ValueError) covers unsupported forms, syntax and fields.
    Callers must check every customer file before handing any of them to Ansible.
    """
    data = parse(text)
    form = form_of(text)
    if form not in ACCEPTED:
        raise Unsupported(f"form {form} is not supported by this code (it accepts {ACCEPTED[0]} and {ACCEPTED[1]})")
    validate(data)
    return form


def check_folder(folder: pathlib.Path) -> list:
    """[(file name, problem)] for each customer file this code does not accept."""
    problems = []
    for path in sorted(folder.glob("*.yaml")):
        try:
            check(path.read_text())
        except Unsupported as error:
            problems.append((path.name, str(error)))
    return problems


def main(argv: list) -> int:
    if argv[1:] == ["current"]:
        print(CURRENT)
        return 0
    if len(argv) in (2, 3) and argv[1] == "check":
        folder = pathlib.Path(argv[2]) if len(argv) == 3 else pathlib.Path(__file__).resolve().parents[2] / "customers"
        if os.environ.get("GITHUB_ACTIONS") == "true":
            # File names, parser diagnostics and OS errors can identify a customer.
            try:
                if not folder.is_dir():
                    print("forms: missing customer folder", file=sys.stderr)
                    return 2
                problems = check_folder(folder)
            except (OSError, ValueError, RecursionError):
                print("forms: could not read or parse customer files", file=sys.stderr)
                return 2
            if problems:
                print("forms: validation failed. Run the form check locally for details.", file=sys.stderr)
                return 1
            print("forms: validation passed")
            return 0
        if not folder.is_dir():
            print(f"forms: no folder {folder}", file=sys.stderr)
            return 2
        problems = check_folder(folder)
        for name, problem in problems:
            print(f"forms: {name}: {problem}", file=sys.stderr)
        if not problems:
            print(f"forms: every file in {folder.name}/ has form {ACCEPTED[0]} or {ACCEPTED[1]}")
        return 1 if problems else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
