"""Signed read-only evidence on the private job socket, isolated from Stream RPC."""
from base64 import b64encode
from dataclasses import asdict
from hashlib import sha256
import json
import time

import cloud_jobs
import github_writer_dispatch as gh
from install_service import require, record
from restore_service import authenticated
from supervised_install import canonical, digest

# Separate installation pins. Neither key is held by this relay.
OWNER_KEY = REPO_KEY = None


class Relay:
    def __init__(self, stream, dispatch, approval, owner, github):
        trust = cloud_jobs.identity()
        keys = OWNER_KEY, REPO_KEY, trust.dispatch, trust.observer
        require(all(type(k) is bytes and len(k) == 32 and any(k) for k in keys)
                and len(set(keys)) == 4 and callable(owner) and callable(github) and owner is not github)
        require(type(dispatch) is gh.Dispatch and gh.positive_int(dispatch.run)
                and gh.matches(gh.SOURCE, dispatch.source))
        lane = stream.peer["lane"]
        require(stream.phase == "challenge" and approval["lane"] == lane
                and approval["source"] == dispatch.source and approval["terms"] == asdict(dispatch.inputs)
                and digest(approval["installed"]) == trust.delegation)
        pull, ci = approval["review"]["pull"], approval["review"]["ci_run"]
        require(gh.positive_int(pull) and gh.positive_int(ci))
        self.identity = dict(lane=lane, account=stream.peer["identity"], execution=stream.peer["execution"],
                             identity=digest(trust._asdict() | dict(dispatch=trust.dispatch.hex(),
                                                                   observer=trust.observer.hex())),
                             repository=gh.REPOSITORY)
        self.order = dict(run=dispatch.run, source=dispatch.source, approval=digest(approval))
        self.dispatch = digest(asdict(dispatch))
        self.stream = stream
        self.owner, self.github = owner, github
        self.keys = keys[:2]
        branch = ["branches/main", "commits/main"]
        self.paths = [None, *branch, f"pulls/{pull}", f"actions/runs/{ci}", f"pulls/{pull}/files",
                      "contents/scripts/runner-canary/pilot-release.json?ref=" + dispatch.source, *branch]
        self.count = 0
        self.held = False

    def receive(self, sock, token, action, raw):
        require(not self.held and type(raw) is bytes and 0 < len(raw) <= 4096)
        self.held = True
        stream = self.stream
        require(self.keys == (OWNER_KEY, REPO_KEY) and stream.phase not in ("pending", "held", "retired"))
        if self.paths:
            require(stream.phase == "challenge")
        else:
            require(stream.phase not in ("challenge", "input"))
        path = self.paths[0] if self.paths else None
        kind = "owner" if path is None else "github"
        require(action == "proof-" + kind)
        row = json.loads(raw)
        stamp, nonce = row["issued"], row["nonce"]
        expected = dict(self.identity, nonce=nonce, issued=stamp, kind=kind, path=path,
                        order=self.order if self.count else None)
        require(raw == canonical(expected) and gh.matches(gh.SHA256, nonce)
                and type(stamp) is int and 0 <= time.time() - stamp < 5)
        stream._verify(sock, token)
        challenge = sha256(raw).hexdigest()
        record(stream.root, stream.prefix + "proof-" + nonce, dict(challenge=challenge, order=stream.pin))
        # Only an independent reader can issue a receipt. It must reconstruct
        # its own assignment and scope. No endpoint or credential from the wire.
        fetch, key = (self.owner, OWNER_KEY) if path is None else (self.github, REPO_KEY)
        signed = fetch(raw)
        reply = authenticated(key, ("worker-" + kind).encode(), signed)
        stream._current()
        require(type(reply.get("observed")) is int and stamp <= reply["observed"] <= time.time() < stamp + 5
                and set(reply) == {"challenge", "observed", "value"} and reply["challenge"] == challenge)
        if path is None:
            data = reply["value"]
            require(set(data) == {"approval","run"} and type(data["run"]) is int
                    and data["run"] == self.order["run"] and digest(data["approval"]) == self.order["approval"])
        if self.paths:
            self.paths.pop(0)
        self.count += 1
        self.held = False
        return canonical(dict(raw=b64encode(signed[0]).decode(), signature=b64encode(signed[1]).decode()))
