#!/usr/bin/env python3
"""Render ansible/roles/openbao-agent/templates/agent.hcl.j2 for test-local.sh.

  render-agent.py <role dir> <output file> name=value ... name:=<json> ...

Uses the role's defaults, then the pairs (name:= takes a JSON value). Jinja
settings as Ansible's template module (trim_blocks). Only for the local test.
"""
import json
import sys
from pathlib import Path

import jinja2
import yaml

role, out, pairs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
values = yaml.safe_load((role / "defaults/main.yml").read_text())
for p in pairs:
    name, value = p.split("=", 1)
    values[name.removesuffix(":")] = json.loads(value) if name.endswith(":") else value
values["ansible_managed"] = "rendered by scripts/openbao/render-agent.py (test only)"
template = jinja2.Template((role / "templates/agent.hcl.j2").read_text(), undefined=jinja2.StrictUndefined, trim_blocks=True)
out.write_text(template.render(values) + "\n")
