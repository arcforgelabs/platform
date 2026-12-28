"""Private stages of the exclusive, admitted Workspace ceremony. No standalone login."""
import json
import os
import re
import sys

import workspace_owner as owner
import workspace_pilot as pilot
from workspace_pilot import require


def check(order, inputs, source, approval, action):
    require(action in ("install", "withdraw") and order["action"] == action)
    require(order["issue"] == 2847 and order["source"] == source and re.fullmatch("[a-f0-9]{40}", source))
    require(owner.digest(order) == approval)
    owner.window(order)
    common = {"issue", "action", "source", "start", "end", "cluster", "node", "group_record", "review"}
    extra = {"pins", "package"} if action == "install" else {"installation", "identity"}
    require(set(order) == common | extra)
    for name in extra | {"cluster", "group_record", "review"}:
        require(re.fullmatch("[a-f0-9]{64}", order[name]))
    require(type(order["node"]) is int and order["node"] in owner.HOSTS)
    if action == "withdraw":
        require(inputs is None)
        return
    require(set(inputs) == {"client", "subject", "reader", "group", "account_email", "secret", "account"})
    require(owner.digest(inputs) == order["package"])
    pilot.plan(inputs["client"], inputs["subject"], inputs["reader"], inputs["group"])
    account = inputs["account"]
    require(account["project_id"] == "arcforge-openbao-identity")
    require(account["client_email"] == inputs["account_email"])
    require(account["client_email"].split("@") == ["openbao-directory-reader", account["project_id"] + "." + pilot.SERVICE_DOMAIN])
    require(account["type"] == "service_account" and account["token_uri"] == "https://oauth2.googleapis.com/token")
    require(account["private_key"] and inputs["secret"])
    require(owner.digest([pilot.MOUNT, inputs["client"], inputs["subject"], inputs["reader"],
                          inputs["group"], inputs["account_email"], account["private_key_id"]]) == order["pins"])


def reserve(order):
    # Separate durable reservation before any owner login, even if setup fails.
    root = owner.STATE.parent
    root.mkdir(mode=0o700, exist_ok=True)
    parent = os.open(root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(parent)
        require(info.st_uid == 0 and not info.st_mode & 0o022)
        if order["action"] == "install":
            os.mkdir(owner.STATE.name, 0o700, dir_fd=parent)
            os.fsync(parent)
        else:
            child = os.open(owner.STATE.name, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent)
            try:
                info = os.fstat(child)
                require(info.st_uid == 0 and not info.st_mode & 0o077)
                journal = owner.Journal(child, order)
                journal._check("begun", order["installation"])
                require("mount" in os.listdir(child))
            finally:
                os.close(child)
        owner.Journal(parent, order)._save("workspace-2847-" + order["action"], owner.digest(order))
    finally:
        os.close(parent)


def main(stage, action):
    require(os.geteuid() == 0 and not os.isatty(0))
    raw = sys.stdin.buffer.read(32769)
    require(0 < len(raw) <= 32768)
    envelope = json.loads(raw)
    require(set(envelope) == {"order", "inputs"})
    require(json.dumps(envelope, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() == raw)
    order, inputs = envelope["order"], envelope["inputs"]
    source, approval = os.environ["WORKSPACE_SOURCE"], os.environ["WORKSPACE_DIGEST"]
    check(order, inputs, source, approval, action)
    if stage == "reserve":
        # Health is unauthenticated. No session has been issued at this point.
        owner.Client(order, "health-only").healthy()
        reserve(order)
        return
    require(stage == "apply")
    directory = os.open(owner.STATE.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        owner.Journal(directory, order)._check("workspace-2847-" + action, approval)
    finally:
        os.close(directory)
    owner.execute(order, approved_digest=approval, release=source, session=os.environ["BAO_TOKEN"], inputs=inputs)
