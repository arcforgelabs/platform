# Historical selector admission functions and gate constants.
# Provenance: 5b1da843289e0dd03478d49579eac072cab4b2cd ansible/roles/gateway-runner/files/platform-operator-command
# Real current fixed route parser supplies unchanged role-run argv.
NO_GO = ("/usr/local/sbin/platform-device-pickup", "/usr/local/sbin/platform-team-gateway")

UNGATED = frozenset((
    "batch.plan", "batch.run", "batch.status", "batch.timer-off", "clawrouter.probe", "clawrouter.snapshot", "console.migrate",
    "customer-gateway.health", "customer-gateway.apply", "customer-gateway.backup-now", "customer-gateway.check", "customer-gateway.model-login",
    "customer-gateway.roboforge-groups-inspect", "customer-gateway.roboforge-binding", "customer-gateway.restore-test", "customer-gateway.sandbox-test", "customer-gateway.users",
    "gateway-widgets.clear-bootstrap-marker", "gateway-widgets.reconcile",
    "island.plan", "keycloak.mail-delivery", "keycloak.playbook", "keycloak.staff-status", "maintenance-gateway.apply", "maintenance-gateway.check", "maintenance-gateway.keys",
    "mint-token.batch", "mint-token.window", "openbao.agent", "openbao.agent-check", "openbao.arc-keys",
    "openbao.drill", "openbao.gate", "openbao.playbook", "openbao.playbook-check", "openbao.raft-check",
    "openbao.raft-playbook", "openbao.raft-playbook-check", "openbao.raft-staff", "openbao.seal-migrate",
    "openbao.snapshot-check", "openbao.staff", "openbao.transit-check", "openbao.unseal-open",
    "openbao.unseal-playbook", "openbao.unseal-playbook-check", "order-setup.backup-key",
    "order-setup.stripe-state-key", "order-setup.stripe-state-keys", "place-key.place", "reviewed-apply.apply",
    "reviewed-apply.c0test-rebuild-plan", "reviewed-apply.c0test-reset-plan", "reviewed-apply.count", "reviewed-apply.support-plan", "reviewed-plan.plan", "reviewed-plan.retire-state", "role-self.check", "role-self.run", "role-self.tools", "stack-setup.keys",
    "stack-setup.state-key", "stack-setup.retire-read-key", "stack-setup.retire-read-key-resend", "staff-keycloak.apply", "staff-keycloak.check", "team-gateway.apply",
    "team-gateway.check", "team-gateway.layout", "tofu.list-outputs", "tofu.new-state-key", "tofu.plan",
    "reviewed-apply.leak-guard-environment-plan", "reviewed-apply.leak-guard-environment-reconcile", "public-guard.list",
    "wazuh.agents", "wazuh.agents-check", "wazuh.manager", "wazuh.manager-check", "wazuh.status", "workstation.apply",
    "workstation.check",
))

def lane_key(rows):
    """The lanes.toml row of one route."""
    tool, *args = rows[0]
    name = os.path.basename(tool).removeprefix("platform-")
    if name == "reviewed-plan":
        return "reviewed-plan.retire-state" if args[0] == "retire-state" else "reviewed-plan.plan"
    if name == "reviewed-apply":
        if args[0] in ("leak-guard-environment-plan", "leak-guard-environment-apply", "leak-guard-environment-reconcile",
                       "c0test-rebuild-plan", "c0test-rebuild", "c0test-reset-plan", "c0test-reset"):
            return "reviewed-apply." + args[0]
        if args[0] == "warp-profile":
            return "reviewed-apply.apply-customers"
        if args[0] == "roboforge-repair-output":
            return "reviewed-apply.roboforge-repair-output"
        if args[0] == "hooks":
            return "reviewed-apply.hooks"
        if args[0] == "warp":
            return "reviewed-apply.warp"
        if args[0] == "warp-session":
            return "reviewed-apply.warp-session"
        if args[0] == "seat-expiry":
            return "reviewed-apply.seat-expiry"
        if "tofu/customers@box-c235hc" in args:
            return "reviewed-apply.support-plan" if args[0] == "support-plan" else "reviewed-apply.support-c235hc"
        return "reviewed-apply.count" if args[0] == "count" else (
            "reviewed-apply.apply-" + args[0][5:] if args[0][5:] in NAMED_GO_APPLY else "reviewed-apply.apply")
    if name == "role-self":
        return {"tools": "role-self.tools", "check": "role-self.check"}.get(args[0], "role-self.run")
    if name == "retire-worker":
        return "retire-worker.delete"
    if name == "key-window":
        return "mint-token.window"
    if name == "wazuh":
        return "wazuh." + args[0] + ("-check" if "--check" in args else "")
    if name == "batch" and args[0] == "timer":
        return "batch.timer-" + args[1]
    return name + "." + args[0]

def needs_go(rows):
    if rows[0][:2] == (BACKUP_RUNNER, "support-receipt-1534"):
        return False
    if rows[0][0] == "/usr/local/sbin/platform-key-window" and rows[0][1] in ("--status", "--close"):
        return False
    return rows[0][0] not in NO_GO and lane_key(rows) not in UNGATED

def sitting_rows(original):
    """sitting <keys>|- <digest>|- | <wire> | <wire> ...: one approval for the key entries and the YubiKey wires."""
    head, *wires = original.split(" | ")
    opened = re.fullmatch(r"sitting (?P<keys>-|" + WINDOW_LIST + r") (?P<digest>-|[0-9a-f]{64})", head)
    if not opened:
        return None
    keys, digest = opened["keys"], opened["digest"]
    entries = [] if keys == "-" else keys.split(",")
    if (len(set(entries)) != len(entries) or not entries and not wires or len(wires) > SITTING_GOS
            or len(set(wires)) != len(wires)):
        raise ValueError("a sitting takes different key entries and at most 16 different YubiKey wires")
    for wire in wires:
        if wire.startswith(("sitting", "key-window", "admit", "job-")) or not needs_go(route(wire)):
            raise ValueError("a sitting lists only YubiKey wire commands")
    encoded = [base64.urlsafe_b64encode(wire.encode()).decode().rstrip("=") for wire in wires]
    return [("/usr/local/sbin/platform-key-window", keys, digest, *encoded)]
