#!/usr/bin/env python3
"""Check the actual maintenance mock plan and the retained customer state moves.

Usage: tofu test -json -verbose > /tmp/maintenance-plan.jsonl
       python3 tests/edge-contract.py /tmp/maintenance-plan.jsonl /tmp/customer-plan.jsonl
No provider calls; accepts only the synthetic owner-test render.
"""
import json
from pathlib import Path
import re
import sys

stack = Path(__file__).resolve().parents[1]
events = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert any(e.get("type") == "test_summary" and e["test_summary"]["status"] == "pass" for e in events), "Owner tests must pass first"
plan = next(e["test_plan"] for e in events if e.get("type") == "test_plan" and e.get("@testrun") == "separate_internal_host")

def resources(module):
    yield from module.get("resources", [])
    for child in module.get("child_modules", []):
        yield from resources(child)

rows = {r["address"]: r["values"] for r in resources(plan["planned_values"]["root_module"])}
app = rows["module.edge.cloudflare_zero_trust_access_application.gateway"]
assert app["domain"] == "aegis.arcforge.au"
assert app["allowed_idps"] == ["idp-arcforge"], "The maintenance call must pass only the reviewed application IdP, not OTP"
assert [(d["type"], d["uri"]) for d in app["destinations"]] == [("public", "aegis.arcforge.au")]
staff = rows["module.edge.cloudflare_zero_trust_access_group.staff"]
assert [i["email"]["email"] for i in staff["include"]] == ["operator@arcforge.au", "member@arcforge.au"]
assert all(i["email_domain"] is None for i in staff["include"]), "No domain-wide staff admission"
support = rows["cloudflare_zero_trust_access_group.support"]
assert [i["email"]["email"] for i in support["include"]] == ["operator@arcforge.au"]
assert all(i["email_domain"] is None for i in support["include"]), "No support domain bypass"
# The allow policies must resolve only to these email groups, never directly to
# a login method that would admit every application-realm user.
for kind, group in [("staff", staff), ("support", support)]:
    policy = rows[f"module.edge.cloudflare_zero_trust_access_policy.{kind}"]
    assert policy["decision"] == "allow"
    assert len(policy["include"]) == 1
    rule = policy["include"][0]
    assert rule["group"]["id"] == group["id"]
    assert all(v is None for k, v in rule.items() if k != "group"), "Only the email group grants admission"
assert rows["module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway"]["name"] == "aegis-gw"
ingress = rows["module.edge.cloudflare_zero_trust_tunnel_cloudflared_config.gateway"]["config"]["ingress"]
assert [i["hostname"] for i in ingress[:2]] == ["aegis.arcforge.au", "aegis-widgets.arcforge.au"]
assert rows["module.edge.cloudflare_r2_bucket.backups"]["name"] == "arcforge-aegis-backups"
assert {rows[a]["name"] for a in rows if a.startswith("module.edge.cloudflare_dns_record.")} == {"aegis.arcforge.au", "aegis-widgets.arcforge.au"}
outputs = plan["configuration"]["root_module"]["outputs"]
assert set(outputs) == {"hostname", "linode_id", "gateway_config", "host_secrets"}, "Keep the runtime handoff narrow"
assert outputs["host_secrets"]["sensitive"] is True
assert set(plan["planned_values"]["outputs"]["gateway_config"]["value"]) == {"hostname", "widget_hostname", "staff", "support_email"}

# Preserve the pre-extraction customer login-selection assertion at the actual
# caller boundary; no test-only module output is needed to inspect a mock plan.
customer_events = [json.loads(line) for line in Path(sys.argv[2]).read_text().splitlines()]
assert any(e.get("type") == "test_summary" and e["test_summary"]["status"] == "pass" for e in customer_events)
customer_plan = next(e["test_plan"] for e in customer_events if e.get("type") == "test_plan" and e.get("@testrun") == "arcforge_login_is_accepted")
customer_rows = {r["address"]: r["values"] for r in resources(customer_plan["planned_values"]["root_module"])}
assert customer_rows["module.edge.cloudflare_zero_trust_access_application.gateway"]["allowed_idps"] == ["idp-arcforge"], "Customer Arc Forge sign-in must remain the only selected IdP"

# A migration is an independent compatibility contract: whole-resource DNS moves
# retain both for_each keys. Do not remove these blocks after new deployments.
expected = {
    "cloudflare_zero_trust_access_group.staff",
    "cloudflare_zero_trust_access_policy.staff",
    "cloudflare_zero_trust_access_policy.support",
    "cloudflare_zero_trust_access_application.gateway",
    "cloudflare_zero_trust_tunnel_cloudflared.gateway",
    "cloudflare_zero_trust_tunnel_cloudflared_config.gateway",
    "data.cloudflare_zero_trust_tunnel_cloudflared_token.gateway",
    "cloudflare_dns_record.gateway",
    "cloudflare_r2_bucket.backups",
}
source = (stack.parent / "modules/customer-gateway/edge.tf").read_text()
moves = dict(re.findall(r"moved\s*\{\s*from\s*=\s*(\S+)\s+to\s*=\s*(\S+)\s*\}", source))
assert moves == {old: "module.edge." + old for old in expected}, "Every former customer edge address must move, never recreate"

# Many boxes per account (customers/README.md, version 2): every box of an
# Arc Forge sign-in account admits the account by its organization claim, and
# a version 1 email_code file keeps its address list.
v2_plan = next(e["test_plan"] for e in customer_events if e.get("type") == "test_plan" and e.get("@testrun") == "version_2_file_plans_one_gateway_per_box")
v2_rows = {r["address"]: r["values"] for r in resources(v2_plan["planned_values"]["root_module"])}
for box in ("cqrs00", "b4x9tz"):
    include = v2_rows[f'module.gateway["{box}"].module.edge.cloudflare_zero_trust_access_group.staff']["include"]
    assert [(i["oidc"]["claim_name"], i["oidc"]["claim_value"], i["oidc"]["identity_provider_id"]) for i in include] == [("organization", "cqrs00", "idp-arcforge")], box
    assert v2_rows[f'module.gateway["{box}"].module.edge.cloudflare_zero_trust_access_application.gateway']["allowed_idps"] == ["idp-arcforge"], box
v1_include = v2_rows['module.gateway["cacme0"].module.edge.cloudflare_zero_trust_access_group.staff']["include"]
assert [i["email"]["email"] for i in v1_include] == ["ann@acme.example", "bob@acme.example"] and all(i["oidc"] is None for i in v1_include)
assert sorted(v2_rows['module.gateway["b4x9tz"].module.host.linode_instance.gateway']["tags"]) == ["box:b4x9tz", "client:cqrs00", "customer", "env:prod", "role:gw"]
assert sorted(v2_rows['module.gateway["cacme0"].module.host.linode_instance.gateway']["tags"]) == ["client:cacme0", "customer", "env:prod", "role:gw"], "A first box keeps its tags"
# Console-driven access: one organization claim rule for the Arc Forge
# account, and no address rule. Support keeps its own group.
account_plan = next(e["test_plan"] for e in events if e.get("type") == "test_plan" and e.get("@testrun") == "account_access_admits_the_arc_forge_account")
account_rows = {r["address"]: r["values"] for r in resources(account_plan["planned_values"]["root_module"])}
# The plan test separately pins this output to Keycloak's internal account.
account_id = account_plan['planned_values']['outputs']['gateway_config']['value']['box']['account']
account_include = account_rows["module.edge.cloudflare_zero_trust_access_group.staff"]["include"]
assert [(i["oidc"]["claim_name"], i["oidc"]["claim_value"], i["oidc"]["identity_provider_id"]) for i in account_include] == [("organization", account_id, "idp-arcforge")]
assert all(i["email"] is None and i["email_domain"] is None for i in account_include)
print("PASS: maintenance edge assembly, sensitive/narrow handoff, 9 customer state moves and the version 2 account claim rule")
