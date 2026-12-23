"""One installed Google task's independent release reads. No listener or credentials.

OWNER and GITHUB take only canonical challenge bytes. Each must independently
authenticate the actual execution and immutable deployment before signing a
fresh observation. Neither receives the task's dispatcher connection.
"""
from dataclasses import dataclass
from hashlib import sha256
import os
import secrets
import time

import cloud_jobs
import cloud_signer
import cloud_transport
import github_writer_dispatch as gh
from install_service import require
import release_snapshot as rs
from restore_service import authenticated
from supervised_install import canonical, digest

OWNER_KEY = GITHUB_KEY = None


def OWNER(raw):
    return cloud_transport.proof("owner", raw)


def GITHUB(raw):
    return cloud_transport.proof("github", raw)


def configured():
    trust = cloud_jobs.identity()
    require(callable(OWNER) and callable(GITHUB) and OWNER != GITHUB)
    keys = (OWNER_KEY, GITHUB_KEY, trust.dispatch, trust.observer)
    require(all(type(k) is bytes and len(k) == 32 and any(k) for k in keys)
            and len(set(keys)) == len(keys))
    return trust


def fields(row, spec):
    """Deny hidden data, missing fields and bool-as-number substitution."""
    if type(spec) is dict:
        require(type(row) is dict and set(row) == set(spec))
        for k, kind in spec.items():
            fields(row[k], kind)
    elif type(spec) is list:
        require(type(row) is list and len(row) == 1)
        fields(row[0], spec[0])
    else:
        require(type(row) is spec)


def routes(source, pull, run):
    require(gh.matches(gh.SOURCE, source) and gh.positive_int(pull) and gh.positive_int(run))
    repo = dict(id=int, full_name=str, owner=dict(id=int))
    branch = [("branches/main", dict(name=str, protected=bool, commit=dict(sha=str))),
              ("commits/main", dict(sha=str))]
    return branch + [
        (f"pulls/{pull}", dict(number=int, merged=bool, merge_commit_sha=str, changed_files=int,
                              head=dict(repo=repo), base=dict(repo=repo, ref=str))),
        (f"actions/runs/{run}", dict(id=int, head_sha=str, head_branch=str, event=str, path=str,
                                   name=str, status=str, conclusion=str, repository=repo, head_repository=repo)),
        (f"pulls/{pull}/files", [dict(filename=str, status=str, sha=str)]),
        (f"contents/{rs.PATH}?ref={source}", dict(path=str, type=str, sha=str, encoding=str, size=int, content=str)),
    ] + branch


@dataclass(frozen=True)
class Target:
    lane: str
    account: str
    execution: str
    identity: str
    repository: str


class Reader:
    def __init__(self, lane):
        self.trust = configured()
        self.endpoints = OWNER, GITHUB, OWNER_KEY, GITHUB_KEY
        self.target = Target(lane, cloud_signer._identity(lane), os.environ["CLOUD_RUN_EXECUTION"],
                             digest(self.trust._asdict() | dict(dispatch=self.trust.dispatch.hex(),
                                                              observer=self.trust.observer.hex())), gh.REPOSITORY)
        self.pending = []
        self.order = None
        self.held = False

    def _ask(self, owner, path):
        require(configured() == self.trust and self.endpoints == (OWNER, GITHUB, OWNER_KEY, GITHUB_KEY))
        require(os.environ["CLOUD_RUN_EXECUTION"] == self.target.execution)
        start = time.monotonic()
        issued = int(time.time())
        challenge = canonical(dict(vars(self.target), nonce=secrets.token_hex(32), issued=issued,
                                   kind="owner" if owner else "github", path=path, order=self.order))
        send, key, purpose = ((OWNER, OWNER_KEY, b"worker-owner") if owner else
                              (GITHUB, GITHUB_KEY, b"worker-github"))
        reply = authenticated(key, purpose, send(challenge))
        now = time.time()
        require(set(reply) == {"challenge", "observed", "value"}
                and reply["challenge"] == sha256(challenge).hexdigest() and type(reply["observed"]) is int
                and issued <= reply["observed"] <= now < issued + 10
                and 0 <= time.monotonic() - start < 10
                and os.environ["CLOUD_RUN_EXECUTION"] == self.target.execution)
        return reply["value"]

    def read(self, lane):
        require(not self.held)
        self.held = True
        require(lane == self.target.lane and not self.pending)
        value = self._ask(True, None)
        require(type(value) is dict and set(value) == {"run", "approval"} and gh.positive_int(value["run"]))
        row = value["approval"]
        require(type(row) is dict and set(row) == {"lane", "source", "installed", "terms", "review"}
                and row["lane"] == lane and digest(row["installed"]) == self.trust.delegation)
        order = dict(run=value["run"], source=row["source"], approval=digest(row))
        if self.order is None:
            self.pending = routes(row["source"], row["review"]["pull"], row["review"]["ci_run"])
            self.order = order
        else:
            require(self.order == order)
        self.held = False
        return row

    def get(self, path):
        require(not self.held)
        self.held = True
        require(self.order and self.pending and self.pending[0][0] == path)
        value = self._ask(False, path)
        fields(value, self.pending.pop(0)[1])
        self.held = False
        return value
