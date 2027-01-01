#!/usr/bin/env python3
"""Arc/Aegis transport library. No CLI/raw-output path; arc-operator-deliver is the one
front end, and it prints only receipts. Private messages go through telegram_sender
or a caller's own send_private."""
import json
import grp
import pwd
import os
from pathlib import Path
import re
import selectors
import ssl
import stat
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit, parse_qs


class Refused(Exception):
    pass


class FollowBroken(Refused):
    """A read failed while following; the job itself is not changed. Read again from offset."""
    def __init__(self, job, offset):
        super().__init__("job read failed; read " + job + " again from offset " + str(offset))
        self.job, self.offset = job, offset


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def trusted_file(path, private=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    stream = os.fdopen(fd, "rb")
    info = os.fstat(fd)
    owner_ok = info.st_uid in (0, os.getuid()) and not info.st_mode & (0o077 if private else 0o022)
    if private and not owner_ok:
        # Stock Agent owns its 0640 sink, shared only with authorized token readers.
        try:
            owner_ok = (info.st_uid == pwd.getpwnam("openbao-agent").pw_uid
                        and info.st_gid == grp.getgrnam("openbao-token").gr_gid
                        and stat.S_IMODE(info.st_mode) == 0o640)
        except KeyError:
            owner_ok = False
    if not stat.S_ISREG(info.st_mode) or not owner_ok or info.st_size > 65536:
        stream.close()
        raise Refused("unsafe local trust/credential file")
    with stream:
        return stream.read(65537)


def capture(argv, env, data=None):
    """Bound captured output, not privileged remote lifetime. No raw diagnostics escape.

    data: the one key of the key input job, at most 8192 bytes, written to the
    child's input and nowhere else. Every other call gives the child no input."""
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as child:
        if data is not None:
            try:
                # One pipe buffer holds it, so this never blocks on the child's output.
                child.stdin.write(data)
                child.stdin.close()
            except OSError:
                child.kill()
                raise Refused("transport failed; remote outcome unknown, reconcile") from None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ, "out")
            selector.register(child.stderr, selectors.EVENT_READ, "err")
            chunks = {"out": bytearray(), "err": bytearray()}
            total = 0
            while selector.get_map():
                for key, _ in selector.select():
                    data = os.read(key.fileobj.fileno(), 4096)
                    if not data:
                        selector.unregister(key.fileobj)
                        continue
                    total += len(data)
                    if total > 1048576:
                        child.kill()
                        raise Refused("transport output limit; remote outcome unknown, reconcile")
                    chunks[key.data].extend(data)
            result = child.wait()
        if result:
            # #1676: say which side ended it, never the raw diagnostics. ssh ends with 255
            # for its own failure (no route, host pin, sign-in, a cut line); any other
            # code is the remote command's own exit (a forced-command refusal is 2).
            failed = Refused("transport failed; remote outcome unknown, reconcile ("
                             + (("ssh exit 255: no SSH session to the gateway, or it was cut" if result == 255 else
                                 "the gateway command ended with exit " + str(result))
                                if os.path.basename(argv[0]) == "ssh" else
                                "exit " + str(result) + " from " + os.path.basename(argv[0])) + ")")
            failed.status = result
            failed.err = bytes(chunks["err"])  # Only send_key reads it, for the gateway's fixed refusal line.
            raise failed
        return bytes(chunks["out"])


def send_key(argv, env, data):
    """The key input job. ssh ends with 255 for a failure of its own; any other
    code is the gateway's, so the caller can tell a refusal from a lost line."""
    try:
        return capture(argv, env, data)
    except Refused as failed:
        status = getattr(failed, "status", 255)
        if status == 255:
            raise
        # The owner's own refusal line is a fixed text that names the slot, the file and
        # the env name, never a value (platform-order-setup key_slot passes on only
        # place-key's own lines). It is passed on only in that form, and never when it
        # holds the key: run 1 of #1230 stopped here with no cause shown.
        key = data.strip()
        said = [line for line in getattr(failed, "err", b"").decode("utf-8", "replace").splitlines()
                if REFUSAL.fullmatch(line) and key not in line.encode()]
        raise Refused("the gateway refused or ended the key job (exit " + str(status) + "); this is not a transport failure. "
                      + (said[-1] + ". " if said else "A slot that holds a key, a missing env file and a wrong form are refused. ")
                      + "Check with admit and the plan of the stack before a retry") from None


# The one stderr line of the key input job that the caller sees (platform-order-setup main).
# "stopped:" names an error type only, for example a lock that was not free in time.
REFUSAL = re.compile(r"platform-order-setup (refused: [A-Za-z0-9 ,;:./_()-]{1,300}|stopped: [A-Za-z]{1,60})")


JOB_ID = r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}"


LOCAL_PILOT_SLOTS = ("local-pilot-plan", "local-pilot-apply")
LOCAL_PILOT_BINDING = (
    r'null|\{"account":"c[0-9a-hjkmnp-tv-z]{5}",'
    r'"id":"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",'
    r'"owner":"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,24}"\}'
)

KEY_SLOTS = {
    **dict.fromkeys(LOCAL_PILOT_SLOTS, LOCAL_PILOT_BINDING),
    # slot -> the form place-key takes for it on the gateway (scripts/gateway/place-key).
    "stripe-plan": r"rk_live_[A-Za-z0-9]{20,200}",
    "stripe-apply": r"rk_live_[A-Za-z0-9]{20,200}",
    "console-checkout": r"rk_(live|test)_[A-Za-z0-9]{20,200}",
    "runner-stripe": r"rk_(live|test)_[A-Za-z0-9]{20,200}",
    "vultr-owner": r"[A-Za-z0-9._-]{8,200}",
    # place-key HEADER_VALUE: printable, no space.
    "metronome-console": r"[\x21-\x7e]{16,512}",
    "metronome-gateway": r"[\x21-\x7e]{16,512}",
    # An OpenAI API key (project or service account key).
    "openai-boxes": r"sk-[A-Za-z0-9_-]{20,400}",
    # A Baseten API key (Samuel 24 Nov 2026: DeepSeek V4.1 Flash on Baseten).
    "baseten-boxes": r"[A-Za-z0-9][A-Za-z0-9._-]{19,399}",
    # A Meta Model API key (Muse Ember, organization account, Standard mode).
    "meta-boxes": r"[A-Za-z0-9][A-Za-z0-9._-]{19,399}",
    # A Boat API key (boat_..., docs.boat.dev): the staging island's key.
    "boat": r"boat_[A-Za-z0-9._-]{11,395}",
    # A SendGrid API key: SG., a 22-character id, a dot, a 43-character secret.
    "website-sendgrid-plan": r"SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}",
    "website-sendgrid-apply": r"SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}",
}
KEYED = r"1166 order-(place-key|replace-key)-(" + "|".join(KEY_SLOTS) + r")"
# #1166: the staff set-up email takes one managed staff email on the input.
STAFF_INVITE = r"1166 keycloak-staff-invite [0-9a-f]{40}"
# The staff Keycloak realm that signs every YubiKey approval link (tofu/staff-keycloak
# output issuer). A config's staff_issuer wins; without one the client uses this.
STAFF_ISSUER = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
JOURNAL_NAME = r"[a-z0-9][a-z0-9-]{2,63}"  # platform-operator-command JOURNAL_NAME
SUPPORT_RECORD = r"job-journal-support (brtnrg|new-customer-vps) ([a-f0-9]{40})"
ORDER_LINK = r"https://[!-~]{1,500}"
STAFF_EMAIL = r"(?!identity@)[a-z0-9][a-z0-9._+-]{0,63}@arcforge[.]au"


def request(command, config, data=None):
    # Config is an owner-installed, non-secret mapping, NOT chat-supplied overrides.
    # data: only the key input job and the staff set-up email of #1166 send input,
    # and they always do (place_key, staff_invite).
    if (data is not None) != bool(re.fullmatch(KEYED, command) or re.fullmatch(STAFF_INVITE, command)):
        raise Refused("only the key input job and the staff set-up email take input, and they need it")
    # #1170: job-start wraps one fixed command (never the private pickup);
    # job-read and job-list take only a job id and an offset, and run no owner.
    started = re.fullmatch(r"job-start(?:-as [a-z0-9][a-z0-9._-]{0,39})?(?: in " + JOURNAL_NAME + r")? (\S.*)", command)
    reads = bool(re.fullmatch(r"job-read " + JOB_ID + r" (0|[1-9][0-9]{0,11})", command)) or command == "job-list"
    # The deploy journal on the gateway: each operator account keeps its own; read, open and close it.
    reads = reads or bool(re.fullmatch(r"job-journal-read " + JOURNAL_NAME, command)) or command == "job-journal-list"
    journal = re.fullmatch(r"job-journal-open " + JOURNAL_NAME + r" " + ORDER_LINK + r"|job-journal-close " + JOURNAL_NAME + r" (done|stopped)", command)
    journal = journal or re.fullmatch(SUPPORT_RECORD, command)
    if started and started[1].startswith("781 "):
        raise Refused("the private pickup cannot run as a job")
    # "admit <job>" asks the gateway if it would admit <job>, and runs nothing (deploy gate step 2).
    command_checked = started[1] if started else command
    if not started and command_checked.startswith("admit "):
        command_checked = command_checked[len("admit "):]
    pickup = re.fullmatch(r"781 device-pickup ([1-9][0-9]{0,6})", command_checked)
    job = re.fullmatch(r"(wazuh-manager|wazuh-agent-(?:gateway|keycloak|staff-keycloak|openbao|openbao-2|openbao-3|openbao-4|openbao-5|openbao-unseal)|wazuh-manager-check|wazuh-agent-(?:gateway|keycloak|staff-keycloak|openbao|openbao-2|openbao-3|openbao-4|openbao-5|openbao-unseal)-check) [0-9a-f]{40}", command_checked)
    team = re.fullmatch(r"846 team-(check|layout|apply|sandbox-test|restore-test|tunnel-proof|tunnel-proof-cleanup) [0-9a-f]{40}", command_checked)
    plan = re.fullmatch(r"tofu-plan-(arc-a2a|box-images|chatwoot-host|sure-host|ci-runner|clawrouter-access|clawrouter-router|clawrouter-staging|clawsweeper-worker|console|crabbox-coordinator|customers|docs-site|edge-logs|edge-rules|estate|gateway-widgets|github|grafana|keycloak|keycloak-host|maintenance-gateway|oce-canary|octopool|prod-forge-gateway|prod-forge-openbao|retire|staff-keycloak|staff-keycloak-host|stripe|tailscale|vultr-identities|wazuh-host|website|work-gateway|xforge-p4-backup|zone-security) [0-9a-f]{40}", command_checked)
    plan = plan or re.fullmatch(r"1118 warp-profile-plan [0-9a-f]{40}", command_checked)
    # Deploy gate step 4: customer and infrastructure jobs (scripts/gateway/lanes.toml), Haven only.
    plan = plan or re.fullmatch(r"1646 leak-guard-environment-plan [0-9a-f]{40}", command_checked)
    plan = plan or re.fullmatch(r"1646 leak-guard-environment-reconcile [0-9a-f]{40} [0-9a-f]{64}", command_checked)
    plan = plan or re.fullmatch(r"1646 public-guard-(prepare|list|verify|secret|activate) [0-9a-f]{40}", command_checked)
    plan = plan or re.fullmatch(r"199 retire-state-inspect [0-9a-f]{40}", command_checked)
    lane = re.fullmatch(r"(customer-(check|apply|users|sandbox-test|backup-now|restore-test) [bc][0-9abcdefghjkmnpqrstvwxyz]{5}|staff-keycloak-(check|apply)|keycloak-(playbook|staff-status|connector-install|connector-failover|connector-token-check|connector-token-sync)|openbao-(operator-client-haven-check|operator-client-haven|playbook-check|raft-playbook-check|unseal-playbook-check|agent-check|agent|raft-check|snapshot-check|transit-check|gate)) [0-9a-f]{40}", command_checked)
    lane = lane or re.fullmatch(r"support-git-check c235hc [0-9a-f]{40}|support-git-repair c235hc [0-9a-f]{40} [0-9a-f]{64}", command_checked)
    lane = lane or re.fullmatch(r"(?:customer-bubblewrap-(?:only|audit|profile) c235hc|1585 roboforge-(?:binding|provider-compare|install|withdraw|groups-inspect|groups-recover-drained|client-refresh)) [0-9a-f]{40}", command_checked)
    # #1184: Gandalf only; no caller stack, path, target or counts.
    # #1196: first set-up of one named stack, Haven only. #1193: tools only, both machines.
    setup = re.fullmatch(r"1196 stack-(state-key|keys)-(chatwoot-host|sure-host|clawrouter-access|clawrouter-router|website) [0-9a-f]{40}", command_checked)
    setup = setup or re.fullmatch(r"199 retire-read-key(?:-resend)? [0-9a-f]{40}", command_checked)
    # Resolve releases/channels first; the sitting always binds a full commit.
    tools = re.fullmatch(r"(tools-run|role-check|role-run|role-status) [0-9a-f]{40}", command_checked)
    # #1287: the ClawRouter snapshot and admin token rotation, Haven only.
    setup = setup or re.fullmatch(r"1287 clawrouter-(snapshot|rotate-admin-token|refresh-boxes|probe-c0test)", command_checked)
    # The YubiKey gate (#1306 step 1): one approval for key entries and YubiKey wires, Haven only.
    # The gateway checks that each wire is a YubiKey route; here only its form.
    head, *wires = command_checked.split(" | ")
    entry = r"(order-state-setup|order-console-key-scopes|keycloak-host-key-scopes|customers-key-scopes|bootstrap-apply-revoke|widgets-setup|widgets-finish-mint|widgets-remint|stack-keys-clawrouter-access|stack-keys-clawrouter-router|stack-keys-website|stack-keys-chatwoot-host|stack-keys-sure-host|clawrouter-rotate-admin-token)"
    sitting = re.fullmatch(r"sitting (?P<keys>-|" + entry + r"(," + entry + r"){0,7}) (-|[0-9a-f]{64})", head)
    if sitting:
        keys = [] if sitting["keys"] == "-" else sitting["keys"].split(",")
        if (len(set(keys)) == len(keys) and (keys or wires) and len(wires) <= 16 and len(set(wires)) == len(wires)
                and all(re.fullmatch(r"[a-z0-9][a-z0-9 ./-]{0,199}", wire)
                        and not wire.startswith(("sitting", "key-window", "admit", "job-")) for wire in wires)):
            setup = sitting
    # #1191: the customer Keycloak mail token into its plan and apply key files, Haven only.
    mail = re.fullmatch(r"1191 keycloak-(mail-delivery|bootstrap-delivery|bootstrap-regrant|management-handoff) [0-9a-f]{40}", command_checked)
    # #1212/#1166: the console's two Keycloak admin keys into OpenBao, Haven only.
    mail = mail or re.fullmatch(r"1212 (keycloak-console-handoff|keycloak-sure-activate|keycloak-host-key-scopes|bootstrap-apply-revoke) [0-9a-f]{40}", command_checked)
    # #1842: Zero Trust groups on the two tofu/customers Cloudflare keys, Haven only.
    mail = mail or re.fullmatch(r"1842 customers-key-scopes [0-9a-f]{40}", command_checked)
    widgets = re.fullmatch(r"1184 widgets-(state-key|bootstrap-plan|bootstrap|mint|setup|finish-mint|remint|plan|apply|reconcile|clear-bootstrap-marker) [0-9a-f]{40}", command_checked)
    # #1266: exact legacy Stripe cleanup; installed source manifest, Haven only.
    cleanup = re.fullmatch(r"1266 stripe-cleanup-(check|apply) [0-9a-f]{40}", command_checked)
    # #1047: the fixed retired-Worker delete, Haven only like the plan route.
    retire = re.fullmatch(r"1047 retire-worker-(hooks|connect) [0-9a-f]{40}", command_checked)
    # #1118: the bounded apply at the journal's exact counts, Haven only.
    apply = re.fullmatch(r"1118 tofu-apply-(prod-forge-openbao|grafana|stripe|console|clawrouter-access|clawrouter-router|keycloak|keycloak-host|vultr-identities|ci-runner|chatwoot-host|sure-host|tailscale|website|edge-rules|customers|github) [0-9a-f]{40} (0|[1-9][0-9]{0,2}) (0|[1-9][0-9]{0,2})", command_checked)
    apply = apply or re.fullmatch(r"1646 leak-guard-environment-apply [0-9a-f]{40} [0-9a-f]{64}", command_checked)
    apply = apply or re.fullmatch(r"1118 warp-profile-apply [0-9a-f]{40}", command_checked)
    apply = apply or re.fullmatch(r"keycloak-tunnel-rotate [0-9a-f]{40}", command_checked)
    operator_route = r"operator-route-install b[0-9a-hjkmnp-tv-z]{5} [0-9a-f]{40} [0-9a-f]{40}"
    apply = apply or re.fullmatch(operator_route, command_checked)
    apply = apply or re.fullmatch(r"console-list-b2ka0z [0-9a-f]{40}", command_checked)
    apply = apply or re.fullmatch(r"1585 roboforge-repair-output-c235hc [0-9a-f]{40}", command_checked)
    rebuild = re.fullmatch(r"(?:c0test-rebuild(?:-plan)?|c0test-reset-plan) [0-9a-f]{40}|c0test-reset(?:-reconcile)? [0-9a-f]{40} [0-9a-f]{64}", command_checked)
    c0test_retire = (re.fullmatch(r"1515 c0test-retire-plan [0-9a-f]{40}", command_checked)
                    or re.fullmatch(r"1515 c0test-retire-apply [0-9a-f]{40} [0-9a-f]{64}", command_checked))
    apply = apply or c0test_retire or rebuild
    apply = apply or re.fullmatch(r"1534 support-ssh-(plan|apply)-c235hc [0-9a-f]{40}", command_checked)
    # #1722: the HubSpot hooks host of one built box, in its own state, Haven only.
    apply = apply or re.fullmatch(r"1722 hooks-apply [bc][0-9abcdefghjkmnpqrstvwxyz]{5} [0-9a-f]{40}", command_checked)
    # #1842: the WARP sign-in switch of one built box, in its own state, Haven only.
    apply = apply or re.fullmatch(r"1842 warp-apply [bc][0-9abcdefghjkmnpqrstvwxyz]{5} [0-9a-f]{40}", command_checked)
    apply = apply or re.fullmatch(r"1842 warp-session [0-9a-f]{40}", command_checked)
    apply = apply or re.fullmatch(r"822 seat-expiry [0-9a-f]{40}", command_checked)
    apply = apply or re.fullmatch(r"2117 grafana-key-dates(-reconcile)? [0-9a-f]{40}", command_checked)
    # #1191: the counts of a plan with the apply keys, never an apply, Haven only.
    apply = apply or re.fullmatch(r"1191 tofu-count-(keycloak|keycloak-host|grafana) [0-9a-f]{40}", command_checked)
    receipt = re.fullmatch(r"support-receipt-1534(?: [0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})?", command_checked)
    if receipt and started:
        raise Refused("the support receipt cannot run as a detached job")
    # Fixed c0test service-state observation, Arc or RoboForge.
    health = re.fullmatch(r"customer-health c0test [0-9a-f]{40}", command_checked)
    # The staging island on Boat (docs/plans/staging-island.md): plan, probe, sweep; Arc or RoboForge.
    health = health or re.fullmatch(r"1645 island-(plan|(probe|sweep) " + JOURNAL_NAME + r") [0-9a-f]{40}", command_checked)
    # #1066: the read-only check run of the test box, Haven only.
    check = re.fullmatch(r"customer-check c0test [0-9a-f]{40}", command_checked)
    # #1166: the fixed jobs of the first team server order, Haven only.
    order = re.fullmatch(r"1166 (console-(migrate|stripe-values|runner-token|account-values|metronome-values|box-status-values|pg-setup|pg-count|pg-copy|pg-copy-back|pg-backups|pg-restore-test|pg-restore|pg-backup-key|pg-restore-test-[0-9]{8}T[0-9]{6}Z|pg-restore-[0-9]{8}T[0-9]{6}Z)|order-(vultr-keys|vultr-keys-chatwoot-host|vultr-keys-sure-host|stripe-state-key|state-buckets|stripe-state-keys|state-setup|console-key-scopes|minter-check|backup-key-[bc][0-9a-hjkmnp-tv-z]{5})) [0-9a-f]{40}", command_checked)
    pilot_handoff = r"1580 console-local-pilot-handoff [0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12} [0-9a-f]{40}"
    order = order or re.fullmatch(pilot_handoff, command_checked)
    # Console-made keys of the order: one key on the input for one fixed slot; never a detached job.
    keyed = re.fullmatch(KEYED, command_checked)
    if keyed and started:
        raise Refused("the key input job cannot run as a detached job")
    invite = re.fullmatch(STAFF_INVITE, command_checked)
    if invite and started:
        raise Refused("the staff set-up email cannot run as a detached job")
    order = order or keyed or invite or (command_checked == "1166 order-remove-key-vultr-owner")
    status = command_checked in ("wazuh-status", "wazuh-alloy-pause")
    # Piece E: the batch run, its dry run, its status and the timer switch; both machines.
    batch = re.fullmatch(r"batch-(status|timer-off)|batch-timer-on " + JOURNAL_NAME + r"|batch-plan [0-9a-f]{40}|batch-run " + JOURNAL_NAME + r" [0-9a-f]{40}", command_checked)
    # #1676: the key window's phase, and a close of the one window of a process; Haven only.
    window = re.fullmatch(r"key-window-(status|close [1-9][0-9]{0,6})", command_checked)
    if window and started:
        raise Refused("the key window status and close run in the foreground only")
    if not window and not journal and not receipt and not health and not batch and not reads and not mail and not setup and not tools and not widgets and not plan and not lane and not apply and not retire and not cleanup and not check and not order and not job and not team and not status and not (pickup and int(pickup[1]) <= 4194304):
        raise Refused("invalid command")
    # Owner-installed selection only: role, principal and account are inseparable.
    identities = {
        "prod-arc-haven": ("openclaw", "arc-platform-operator", "arc-operator"),
        "prod-gw-c235hc-01": ("roboforge", "roboforge-platform-operator", "roboforge-operator"),
        "prod-arc-maint-01": ("aegis", "aegis-platform-operator", "aegis-operator"),
    }
    identity = config.get("machine_identity", "prod-arc-haven")
    if identity != "prod-arc-haven" and any(
            match and match[2] in LOCAL_PILOT_SLOTS
            for match in (re.fullmatch(KEYED, wire) for wire in (command_checked, *wires))):
        raise Refused("Console Local pilot binding is Arc/Haven only")
    if any(wire.startswith("operator-route-install ") for wire in (command_checked, *wires)) and (
            identity != "prod-arc-haven" or (wires and (head != "sitting - -" or len(wires) != 1
                                                       or not re.fullmatch(operator_route, wires[0])))):
        raise Refused("operator route requires a separate Arc/Haven approval")
    if identity != "prod-arc-haven" and (command_checked.startswith("console-list-b2ka0z ")
            or any(wire.startswith("console-list-b2ka0z ") for wire in wires)):
        raise Refused("Console listing is Arc/Haven only")
    if identity != "prod-arc-haven" and any(re.fullmatch(pilot_handoff, wire) for wire in (command_checked, *wires)):
        raise Refused("Console Local pilot handoff is Arc/Haven only")
    if "2117 grafana-key-dates" in command_checked and identity != "prod-arc-haven":
        raise Refused("key-date repair is Arc/Haven only")
    if ("leak-guard-environment-" in command_checked or "public-guard-" in command_checked) and identity != "prod-arc-haven":
        raise Refused("leak-guard environment route is Haven only")
    if re.fullmatch(r"199 retire-read-key(?:-resend)? [0-9a-f]{40}", command_checked) and identity != "prod-arc-haven":
        raise Refused("retirement read-key setup is Haven only")
    if re.search(r"(?:^| \| )openbao-operator-client-haven(?:-check)? [0-9a-f]{40}(?:$| \| )", command_checked) and identity != "prod-arc-haven":
        raise Refused("client file refresh is Arc/Haven only")
    if (identity != "prod-arc-haven" and any(re.fullmatch(
            r"keycloak-(?:connector-(?:install|failover|token-check|token-sync)|tunnel-rotate) [0-9a-f]{40}", wire
    ) for wire in (command_checked, *wires))):
        raise Refused("Keycloak tunnel work is Arc/Haven only")
    if not (journal or reads) and re.search(r"(?:^| \| )customer-bubblewrap-profile ", command_checked) and identity != "prod-arc-haven":
        raise Refused("c235hc profile repair is Arc/Haven only")
    if identity not in identities:
        raise Refused("unrecognized installed machine identity")
    if re.search(r"1118 warp-profile-(?:plan|apply) ", command_checked) and identity != "prod-arc-haven":
        raise Refused("shared WARP profile route is Arc only")
    if (c0test_retire or any(wire.startswith("1515 c0test-retire-") for wire in wires)) and identity != "prod-arc-haven":
        raise Refused("c0test retirement is Arc/Haven only")
    if (rebuild or re.search(r"(?:^| \| )c0test-reset [0-9a-f]{40} [0-9a-f]{64}(?:$| \| )", command_checked)) and identity != "prod-arc-haven":
        raise Refused("c0test rebuild is Arc/Haven only")
    if not (journal or reads) and re.search(r"(?:^| \| )1585 roboforge-client-refresh ", command_checked) and identity != "prod-arc-haven":
        raise Refused("RoboForge client refresh is Arc/Haven only")
    if receipt and identity != "prod-gw-c235hc-01":
        raise Refused("support receipt route is RoboForge only")
    if identity == "prod-gw-c235hc-01" and re.fullmatch(r"1166 order-backup-key-c235hc [0-9a-f]{40}", command_checked):
        raise Refused("backup-key custody route remains Arc only")
    # 846 team-* is prod-arc-haven-02, not RoboForge's c235hc.
    if identity == "prod-gw-c235hc-01" and team:
        raise Refused("team gateway route is Arc/Aegis only")
    if health and identity not in ("prod-arc-haven", "prod-gw-c235hc-01"):
        raise Refused("health route is Arc/RoboForge only")
    if (setup or mail or widgets or plan or lane or apply or retire or cleanup or check or order or window) and identity not in ("prod-arc-haven", "prod-gw-c235hc-01"):
        raise Refused("plan, apply, retire, widgets, set-up, mail delivery, check and order routes are Arc and RoboForge only")
    signing_role, principal, account = identities[identity]
    host = config["gateway_host"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,252}", host):
        raise Refused("invalid fixed gateway host")
    # One origin, or a list of every Raft voter: a standby forwards the signing
    # request to the leader, so the next voter is tried when one is down or sealed.
    origins = config["openbao_addr"]
    origins = [origins] if isinstance(origins, str) else origins
    if not isinstance(origins, list) or not 1 <= len(origins) <= 7:
        raise Refused("invalid fixed OpenBao origin")
    for origin in origins:
        addr = urlsplit(origin) if isinstance(origin, str) else None
        if not addr or addr.scheme != "https" or not addr.hostname or addr.username or addr.password or addr.query or addr.fragment or addr.path not in ("", "/"):
            raise Refused("invalid fixed OpenBao origin")
    known = str(Path(config["known_hosts"]).absolute())
    trusted_file(known)
    token = trusted_file(config["machine_token_file"], private=True).decode().strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,4096}", token):
        raise Refused("invalid machine token")
    env = {"PATH": "/usr/bin:/bin", "LANG": "C"}
    context = ssl.create_default_context(cafile=config.get("openbao_ca"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context), NoRedirect())
    # Linux Haven: ephemeral private key and certificate stay on tmpfs, not repo/disk.
    with tempfile.TemporaryDirectory(prefix="operator-", dir="/dev/shm") as directory:
        key = str(Path(directory) / "key")
        capture(["/usr/bin/ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], env)
        body = {"public_key": Path(key + ".pub").read_text(), "valid_principals": principal, "ttl": "5m"}
        raw = None
        for i, origin in enumerate(origins):
            req = urllib.request.Request(origin.rstrip("/") + "/v1/ssh-operators/sign/" + signing_role, data=json.dumps(body).encode(), headers={"X-Vault-Token": token, "Content-Type": "application/json"})
            try:
                with opener.open(req, timeout=10) as reply:
                    raw = reply.read(65537)
                break
            except urllib.error.HTTPError as error:
                # 5xx: this voter is sealed or has no leader. Any 4xx is the answer.
                if error.code < 500 or i == len(origins) - 1:
                    raise
            except (urllib.error.URLError, OSError):
                if i == len(origins) - 1:
                    raise
        if len(raw) > 65536:
            raise Refused("issuer response too large")
        certificate = json.loads(raw)["data"]["signed_key"]
        if not certificate.startswith("ssh-ed25519-cert-v01@openssh.com ") or len(certificate) > 16384:
            raise Refused("unexpected certificate")
        Path(key + "-cert.pub").write_text(certificate)
        ssh = ["/usr/bin/ssh", "-F", "/dev/null", "-p", "2222", "-T", "-i", key]
        for option in ["BatchMode=yes", "IdentitiesOnly=yes", "IdentityAgent=none", "StrictHostKeyChecking=yes", "GlobalKnownHostsFile=/dev/null", "UserKnownHostsFile=" + known, "KnownHostsCommand=none", "ForwardAgent=no", "ClearAllForwardings=yes", "PermitLocalCommand=no", "ControlMaster=no", "ControlPath=none", "ControlPersist=no", "ConnectTimeout=15", "ServerAliveInterval=15", "ServerAliveCountMax=2", "PreferredAuthentications=publickey", "PasswordAuthentication=no", "KbdInteractiveAuthentication=no"]:
            ssh += ["-o", option]
        argv = ssh + [account + "@" + host, command]
        return capture(argv, env) if data is None else send_key(argv, env, data)


def place_key(slot, config, read_secret, *, replace=False):
    """Place one console-made key of the first team server order (#1166) on the gateway.

    read_secret: an adapter of the owning turn. It returns the key as bytes from a
    private source (for example the clipboard of the browser that showed it), never
    from chat text or model input. The key goes to SSH on its input only: it is
    never returned, logged or in argv. The form is checked here first,
    and place-key checks it again on the gateway. Returns the slot and the verb only.
    """
    if slot not in KEY_SLOTS:
        raise Refused("unknown key slot")
    try:
        data = read_secret()
    except Exception:
        raise Refused("the private key source failed; nothing was sent") from None
    if not isinstance(data, bytes) or len(data) > 8192:
        raise Refused("the private key source must give one key as bytes")
    data = data.strip(b"\r\n")
    if not re.fullmatch(KEY_SLOTS[slot].encode(), data):
        raise Refused("the private key source did not hold one key of the form of " + slot)
    verb = "replace-key" if replace else "place-key"
    request("1166 order-" + verb + "-" + slot, config, data + b"\n")
    return {"slot": slot, "placed": verb}


def staff_invite(sha, email, config):
    """Send the stock set-up email to one managed staff email (#1166).

    The email goes on the input, never in argv. Its form is checked here; the
    gateway owner refuses an email that is not in the managed roster output.
    Never retried: a timeout may already have sent the mail. Returns the job only.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Refused("give the full main SHA")
    if not isinstance(email, str) or not re.fullmatch(STAFF_EMAIL, email):
        raise Refused("give one individual Arc Forge staff email")
    request("1166 keycloak-staff-invite " + sha, config, email.encode() + b"\n")
    return {"job": "keycloak-staff-invite", "sent": "once"}


def start(command, config, caller=None, journal=None):
    """Start one fixed command as a detached gateway job. Returns its job id at once.

    caller: a short name for the agent or sub-agent that starts it, kept on the
    job record with the certificate's key id. It is a label, not a permission.
    journal: an open journal on the gateway (journal_open); the gateway then
    writes the job's start, exit code and last output lines in it."""
    if caller is not None and not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,39}", caller):
        raise Refused("invalid caller label")
    if journal is not None and not re.fullmatch(JOURNAL_NAME, journal):
        raise Refused("invalid journal name")
    head = "job-start" if caller is None else "job-start-as " + caller
    answer = json.loads(request(head + ("" if journal is None else " in " + journal) + " " + command, config))
    if not re.fullmatch(JOB_ID, answer.get("job", "")):
        raise Refused("unexpected job-start answer")
    return answer["job"]


def read_again(command, config, *, tries=3, wait=(5, 15), sleep=time.sleep):
    """A read that changes nothing, tried again after a lost line (#1676).

    Only the job read, the job list, the journal reads and the window status come here: each one
    only reads, so a second try cannot run anything twice. A refusal from the
    gateway itself is not tried again."""
    for attempt in range(tries):
        try:
            return request(command, config)
        except Refused as failed:
            # Only ssh's own exit 255 is a lost line; a local refusal has no status.
            if getattr(failed, "status", None) != 255 or attempt == tries - 1:
                raise
        except urllib.error.HTTPError:
            raise  # the signer answered: a 4xx is its answer, and request tried every voter for a 5xx
        except (urllib.error.URLError, OSError):  # the certificate signing did not answer
            if attempt == tries - 1:
                raise Refused("read failed: the certificate signing did not answer; nothing changed, read again") from None
        sleep(wait[min(attempt, len(wait) - 1)])


def read(job, offset, config, *, sleep=time.sleep):
    """New output of a job from offset, and its state: starting, running, done or lost."""
    if not re.fullmatch(JOB_ID, job) or not isinstance(offset, int) or offset < 0:
        raise Refused("invalid job read")
    answer = json.loads(read_again("job-read " + job + " " + str(offset), config, sleep=sleep))
    if answer.get("job") != job or answer.get("state") not in ("starting", "running", "done", "lost"):
        raise Refused("unexpected job-read answer")
    return answer


def jobs(config, *, sleep=time.sleep):
    """The newest 50 jobs of this machine's account, any session."""
    return json.loads(read_again("job-list", config, sleep=sleep))["jobs"]


def record_support_order(target, source, config):
    """Record the v0 installation request. Never launch or authorize a job."""
    command = f"job-journal-support {target} {source}"
    if not re.fullmatch(SUPPORT_RECORD, command):
        raise Refused("invalid support order")
    answer = json.loads(request(command, config))
    expected = {"journal": f"v0-{target}-{source}", "state": "recorded",
                "target": target, "source": source}
    if answer != expected:
        raise Refused("unexpected support order answer")
    return answer


def journal_open(name, order, config):
    """Open a deploy journal on the gateway, bound to the link of Samuel's order."""
    if not re.fullmatch(JOURNAL_NAME, name) or not re.fullmatch(ORDER_LINK, order):
        raise Refused("invalid journal name or order link")
    answer = json.loads(request("job-journal-open " + name + " " + order, config))
    if answer != {"journal": name, "state": "open", "order": order}:
        raise Refused("unexpected journal-open answer")
    return answer


def journal_close(name, result, config):
    """Close a journal: done (every job verified) or stopped."""
    if not re.fullmatch(JOURNAL_NAME, name) or result not in ("done", "stopped"):
        raise Refused("invalid journal close")
    answer = json.loads(request("job-journal-close " + name + " " + result, config))
    if answer != {"journal": name, "state": "closed", "result": result}:
        raise Refused("unexpected journal-close answer")
    return answer


def journal_read(name, config, *, sleep=time.sleep):
    """One journal: its order, each job's start, and each job's exit and last lines."""
    if not re.fullmatch(JOURNAL_NAME, name):
        raise Refused("invalid journal name")
    answer = json.loads(read_again("job-journal-read " + name, config, sleep=sleep))
    if answer.get("journal") != name or answer.get("state") not in ("open", "closed", "recorded"):
        raise Refused("unexpected journal-read answer")
    return answer


def journals(config, *, sleep=time.sleep):
    """The newest 50 journals of this machine's account."""
    return json.loads(read_again("job-journal-list", config, sleep=sleep))["journals"]


WINDOW_STATES = ("none", "waiting", "open", "closed", "gone")


def window_status(config, *, sleep=time.sleep):
    """The phase of the last key window, from the gateway's own record (#1676). Reads no key.

    none: no window since the gateway started. waiting: the device approval is not
    recorded yet. open: the approval is recorded; "unused" lists the turns left.
    closed: it ended ("reason": all used, time limit, cancelled, not approved or
    stopped). gone: its process ended with no close. Read this, not a clock,
    before a new sitting: only waiting and open hold the lock."""
    answer = json.loads(read_again("key-window-status", config, sleep=sleep))
    if not isinstance(answer, dict) or answer.get("window_status") not in WINDOW_STATES:
        raise Refused("unexpected key window status")
    return answer


def window_close(pid, config):
    """Stop the waiting or open key window that process pid runs (#1676). Never tried again.

    Use the pid from window_status. A waiting window drops its device code, so a
    later approval of that code opens nothing; an open window gives no more turns.
    A job that already had its turn runs on. Then read window_status again: closed
    means a new sitting can start at once."""
    if isinstance(pid, bool) or not isinstance(pid, int) or not 1 <= pid <= 4194304:
        raise Refused("invalid window process")
    try:
        answer = json.loads(request("key-window-close " + str(pid), config))
    except Refused as failed:
        if getattr(failed, "status", 255) == 5:
            raise Refused("no waiting or open window runs as this process; nothing changed") from None
        if getattr(failed, "status", 255) == 4:
            raise Refused("the window did not end in time; read window_status again") from None
        raise
    if not isinstance(answer, dict) or answer.get("window_close") != "closed" or answer.get("window") != pid:
        raise Refused("unexpected key window close answer")
    return answer


def follow(job, config, on_output, *, offset=0, poll=10, sleep=time.sleep):
    """Give each new piece of output to on_output while the job runs; return the last read.

    A transport failure here does not change the job: it keeps running on the
    gateway. FollowBroken carries the offset to read again from; never start the
    job again blindly.
    """
    while True:
        try:
            answer = read(job, offset, config, sleep=sleep)
        except Refused:
            raise FollowBroken(job, offset) from None
        if answer["text"]:
            on_output(answer["text"])
        offset = answer["next"]
        if answer["more"]:
            continue
        if answer["state"] in ("done", "lost"):
            return answer
        sleep(poll)


def approval_steps(output):
    """From the output of a batch job (order-state-setup, 1184 widgets-setup, 1196 stack-keys):
    its approval process and the whole list of steps that the one approval covers.

    Refused unless the output holds one approval process and steps 1 to m in
    order, all from one job, so a list that was read only in part never goes
    into a message."""
    text = output.decode("utf-8", "replace") if isinstance(output, bytes) else output
    job = r"(platform-order-setup|platform-gateway-widgets|platform-stack-setup|mint-token)"
    pids = re.findall(r"^" + job + r": approval process ([1-9][0-9]{0,6})$", text, re.M)
    # A key window lists jobs, not steps: "job n of m: <entry>".
    rows = re.findall(r"^" + job + r": this one approval covers ((?:step|job) ([1-9]|1[0-9]|2[0-4]) of ([1-9]|1[0-9]|2[0-4]): (?:(?:mint|revoke) [a-z0-9][a-z0-9-]{0,99}|(?:order-state-setup|order-console-key-scopes|keycloak-host-key-scopes|customers-key-scopes|bootstrap-apply-revoke|widgets-setup|widgets-finish-mint|widgets-remint|stack-keys-clawrouter-access|stack-keys-clawrouter-router|stack-keys-website|stack-keys-chatwoot-host|stack-keys-sure-host|clawrouter-rotate-admin-token)|go [a-z0-9][a-z0-9 ./-]{0,199}))$", text, re.M)
    if (len(pids) != 1 or not rows or {row[0] for row in rows} != {pids[0][0]}
            or [(int(n), int(m)) for _, _, n, m in rows] != [(n, len(rows)) for n in range(1, len(rows) + 1)]):
        raise Refused("the job output does not hold one approval process and its whole step list")
    # A sitting names the bound order it is for (queue-check's digest): at most one line, from the same job.
    digests = re.findall(r"^" + job + r": this one approval is for the order with digest ([0-9a-f]{64})$", text, re.M)
    if len(digests) > 1 or {row[0] for row in digests} - {pids[0][0]}:
        raise Refused("the job output names more than one order")
    return {"pid": int(pids[0][1]), "covers": [row[1] for row in rows], "digest": digests[0][1] if digests else None}


def deliver_approval(pid, config, send_private, *, audience, expected_path, covers=(), digest=None):
    """Send the approval link to Samuel's private chat; return only the receipt.

    The owner must have verified this exact audience as Samuel's private destination.
    send_private returns an accepted delivery receipt. None uses telegram_sender: this
    process posts through Arc's own bot, so the link and the code never reach the
    caller's tool output (#1676). No URI/code in return/logs.
    covers: for a batch job, the "this one approval covers step ..." lines of the job
    output (step, verb and token name only; approval_steps reads them), so the message
    lists every step. The list must be steps 1 to m in order. It is the job's output as
    the caller read it: the gateway does not check the message, and what one approval
    can do is fixed by the job's code.
    digest: the order's digest that approval_steps read, or None.
    """
    covers = list(covers)
    if digest is not None and not (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise Refused("unverified order digest")
    if len(covers) > 24 or not all(isinstance(line, str) and re.fullmatch(
            "(step|job) " + str(number) + " of " + str(len(covers)) + r": ((mint|revoke) [a-z0-9][a-z0-9-]{0,99}|(order-state-setup|order-console-key-scopes|keycloak-host-key-scopes|customers-key-scopes|bootstrap-apply-revoke|widgets-setup|widgets-finish-mint|widgets-remint|stack-keys-clawrouter-access|stack-keys-clawrouter-router|stack-keys-website|stack-keys-chatwoot-host|stack-keys-sure-host|clawrouter-rotate-admin-token)|go [a-z0-9][a-z0-9 ./-]{0,199})", line)
            for number, line in enumerate(covers, 1)):
        raise Refused("unverified batch step list")
    if not audience or audience != config.get("samuel_private_audience"):
        raise Refused("unverified private audience")
    if expected_path not in ("kv-admin/data/cloudflare/master", "kv-admin/data/linode/parent", "c235hc/git-repair"):
        raise Refused("unverified parent request")
    if send_private is None:
        send_private = telegram_sender(config)
    raw = request("781 device-pickup " + str(pid), config)
    if len(raw) > 8192:
        raise Refused("pickup too large")
    data = json.loads(raw)
    uri = data.get("verification_uri_complete") if isinstance(data, dict) else None
    if not isinstance(uri, str):
        raise Refused("pickup has no approval link")
    target, issuer = urlsplit(uri), urlsplit(config.get("staff_issuer") or STAFF_ISSUER)
    if data.get("pid") != int(pid) or target.scheme != "https" or target.netloc != issuer.netloc or target.username or target.password or len(uri) > 4096 or any(ord(c) < 32 for c in uri):
        raise Refused("pickup did not match live job and issuer")
    code = data.get("user_code", "")
    if data.get("request_path") != expected_path or not re.fullmatch(r"[A-Za-z0-9-]{4,64}", code) \
            or parse_qs(target.query).get("user_code") != [code] \
            or target.path != issuer.path.rstrip("/") + "/device" or target.fragment:
        raise Refused("pickup does not match expected parent and comparable code")
    try:
        # A sitting of YubiKey jobs only reads no key: the sign-in names the parent path only as its flow.
        go_only = bool(covers) and all(line.split(": ", 1)[1].startswith("go ") for line in covers)
        asks = (" asks you to approve a sitting of YubiKey jobs. It reads no key (the sign-in names " + expected_path +
                " only as its flow)." if go_only else
                " asks to read " + expected_path + " (for your record; the Keycloak page does not show it).")
        client_name = "c235hc fixed Git repair - Samuel only" if expected_path == "c235hc/git-repair" else "vendor-parent approval"
        receipt = send_private(audience=audience, message="Gateway job " + str(pid) + asks +
                               (" It is for the order with digest " + digest[:12] + "." if digest else "") +
                               (" This one approval covers: " + "; ".join(covers) + "." if covers else "") +
                               " Approve only if the page shows code " +
                               code + ". If a consent screen shows, the client must say " + client_name + ". " + uri)
    except Exception:
        raise Refused("private delivery failed; outcome unconfirmed, reconcile") from None
    if not isinstance(receipt, dict) or receipt.get("accepted") is not True or not isinstance(receipt.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9:_-]{1,256}", receipt["id"]):
        raise Refused("delivery unconfirmed; do not restart flow or retry blindly")
    return {"pid": int(pid), "delivered": True, "receipt_id": receipt["id"]}


# Haven-side private delivery (#1676): the approval message goes straight from this
# process to Samuel's Telegram chat with Arc, through Arc's own bot. The link and the
# code never come back to the caller, so they never enter a tool's output.
OPENCLAW_CONFIG = "~/.openclaw/openclaw.json"
TELEGRAM_API = "https://api.telegram.org"
BOT_TOKEN = re.compile(r"[0-9]{5,15}:[A-Za-z0-9_-]{30,100}")


def owned_text(path, limit):
    """A regular file of this user or root, not a link, that no other user can change."""
    try:
        fd = os.open(os.path.expanduser(path), os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise Refused("cannot open " + os.path.basename(path)) from None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.getuid())
                or info.st_mode & 0o022 or info.st_size > limit):
            raise Refused("unsafe file " + os.path.basename(path))
        return stream.read(limit + 1).decode("utf-8", "strict")


def telegram_token(config, environ=os.environ):
    """Arc's bot token, as OpenClaw finds it for the default Telegram account, and the
    name of its form. The value stays in this process. tokenFile beats botToken, and
    botToken beats TELEGRAM_BOT_TOKEN (the OpenClaw rule)."""
    openclaw = json.loads(owned_text(config.get("openclaw_config") or OPENCLAW_CONFIG, 4194304))
    telegram = (openclaw.get("channels") or {}).get("telegram") or {}
    if not isinstance(telegram, dict):
        raise Refused("OpenClaw has no Telegram channel")
    if isinstance(telegram.get("tokenFile"), str):
        form, token = "tokenFile", owned_text(telegram["tokenFile"], 4096).strip()
    elif isinstance(telegram.get("botToken"), str):
        value = telegram["botToken"]
        name = re.fullmatch(r"\$\{([A-Z][A-Z0-9_]{0,127})\}|\$([A-Z][A-Z0-9_]{0,127})", value)
        form, token = ("botToken env", environ.get(name.group(1) or name.group(2), "")) if name else ("botToken", value)
    elif isinstance(telegram.get("botToken"), dict):
        ref = telegram["botToken"]
        source, provider, ref_id = ref.get("source"), ref.get("provider"), ref.get("id")
        form = "botToken " + str(source) + " ref"
        if source == "env" and isinstance(ref_id, str):
            token = environ.get(ref_id, "")
        elif source == "file" and isinstance(ref_id, str):
            entry = ((openclaw.get("secrets") or {}).get("providers") or {}).get(provider) or {}
            if not isinstance(entry, dict) or entry.get("source", "file") != "file" or not isinstance(entry.get("path"), str):
                raise Refused("the Telegram token names a file provider that is not set")
            text = owned_text(entry["path"], 1048576)
            if entry.get("mode") == "singleValue":
                token = text.rstrip("\n") if ref_id == "value" else ""
            else:
                token = json.loads(text)
                if not ref_id.startswith("/"):
                    raise Refused("the Telegram token file ref is not a JSON pointer")
                for part in ref_id[1:].split("/"):
                    part = part.replace("~1", "/").replace("~0", "~")
                    token = token.get(part) if isinstance(token, dict) else None
        else:
            raise Refused("the Telegram token form '" + form + "' is not read here; give the bot a tokenFile")
    else:
        form, token = "TELEGRAM_BOT_TOKEN", environ.get("TELEGRAM_BOT_TOKEN", "")
    if not isinstance(token, str) or not BOT_TOKEN.fullmatch(token):
        raise Refused("no usable Telegram token (form: " + form + ")")
    return token, form


def telegram_call(token, method, body, *, opener=None):
    """One Bot API call. An error never carries the address, because the address holds the token."""
    opener = opener or urllib.request.build_opener(NoRedirect)
    data = json.dumps(body).encode()
    try:
        with opener.open(urllib.request.Request(TELEGRAM_API + "/bot" + token + "/" + method, data=data,
                                                headers={"Content-Type": "application/json"}), timeout=20) as reply:
            answer = json.loads(reply.read(65536))
    except urllib.error.HTTPError as failed:
        raise Refused("Telegram refused " + method + " (HTTP " + str(failed.code) + ")") from None
    except Exception:
        raise Refused("Telegram did not answer " + method + "; outcome unknown") from None
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        raise Refused("Telegram refused " + method)
    return answer.get("result")


def telegram_sender(config, *, opener=None, environ=os.environ):
    """The send_private for deliver_approval: posts to the one verified audience only.
    It returns only {accepted, id}."""
    token, _ = telegram_token(config, environ)
    audience = config.get("samuel_private_audience") or ""
    chat = re.fullmatch(r"telegram:([1-9][0-9]{4,14})", audience)
    if not chat:
        raise Refused("unverified private audience")

    def send_private(*, audience, message):
        if audience != config["samuel_private_audience"]:
            raise Refused("unverified private audience")
        result = telegram_call(token, "sendMessage", {"chat_id": int(chat.group(1)), "text": message,
                                                     "disable_web_page_preview": True, "protect_content": True},
                               opener=opener)
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if isinstance(message_id, bool) or not isinstance(message_id, int):
            raise Refused("Telegram gave no message id")
        return {"accepted": True, "id": "telegram:" + chat.group(1) + ":" + str(message_id)}
    return send_private


def telegram_check(config, *, opener=None, environ=os.environ):
    """Proves the token and the audience with no message: the bot's own name and the token's form."""
    token, form = telegram_token(config, environ)
    if not re.fullmatch(r"telegram:[1-9][0-9]{4,14}", config.get("samuel_private_audience") or ""):
        raise Refused("unverified private audience")
    me = telegram_call(token, "getMe", {}, opener=opener)
    name = me.get("username") if isinstance(me, dict) else None
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_]{3,64}", name):
        raise Refused("Telegram gave no bot name")
    return {"telegram": "ok", "bot": name, "token_form": form, "audience": config["samuel_private_audience"]}
