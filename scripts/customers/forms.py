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

Plain text only: no YAML library, no network, no secret.
"""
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


def check(text: str) -> int:
    """The file's form, or Unsupported when this code does not accept it."""
    form = form_of(text)
    if form not in ACCEPTED:
        raise Unsupported(f"form {form} is not supported by this code (it accepts {ACCEPTED[0]} and {ACCEPTED[1]})")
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
