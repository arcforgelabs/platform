"""Offline custody component. No network, authorization, publisher or job entrypoint.

An installed owner must supply verified Staff evidence, held locks and independent
readers. A record here cannot authorize execution. Use a private, durable store
outside the reset target. Never recreate a missing store during recovery.
"""
import sqlite3
import re
from pathlib import Path
from reset_types import HOST, REPO, canonical, decode, digest, exact, hex_id, require


def elapsed_ms(events, now, *, closed=False):
    """Replay the independent queue owner's complete monotonic millisecond log.

    An opening starts before blocking merges. Only a verified protected merge
    closes the interval. A restart needs continuous time evidence from the owner.
    """
    require(type(now) is int and type(events) is list and events, "missing pause ledger")
    elapsed, last = 0, -1
    for index, event in enumerate(events):
        exact(event, "sequence kind at")
        at = event["at"]
        require(type(at) is int and last <= at <= now and at >= 0
                and type(event["sequence"]) is int and event["sequence"] == index
                and event["kind"] == ("protected-merge" if index % 2 else "pause"), "pause evidence")
        if index % 2:
            elapsed += at - last
        last = at
    require(len(events) % 2 == int(not closed), "wrong interval state")
    return elapsed + (0 if closed else now - last)


def bind(raw):
    m = decode(raw)
    exact(m, "repo host action refs inventory backup extra managed releases original installed policy successor rollback nonce expires journal")
    require((m["repo"], m["host"], m["action"]) == (REPO, HOST, "reset-once"), "scope")
    for key in ("inventory", "backup", "extra", "managed", "releases", "original", "installed", "policy", "successor", "rollback", "nonce"):
        hex_id(m[key], 64)
    require(type(m["expires"]) is int and m["journal"] == "gateway-history-" + m["nonce"][:32], "attempt")
    refs = m["refs"]
    exact(refs, "before after renames retain")
    check_refs(refs)
    return digest(b"gateway/reset-once/v2\0" + raw)


def check_refs(refs):
    exact(refs, "before after renames retain")
    old, new, names, retain = (refs[k] for k in ("before", "after", "renames", "retain"))
    for mapping in old, new:
        require(type(mapping) is dict and "refs/heads/main" in mapping, "missing main")
        for name, oid in mapping.items():
            require(re.fullmatch(r"refs/(heads|tags)/[A-Za-z0-9._/-]+", name)
                    and ".." not in name and all(part and not part.startswith(".")
                    and not part.endswith((".lock", ".")) for part in name.split("/")), "invalid ref")
            hex_id(oid)
            require(oid != "0"*40, "invalid object")
    require(type(names) is dict and set(names) == old.keys()-new.keys()
            and all(k.startswith("refs/heads/") and type(v) is str and v.startswith("refs/heads/")
                    for k,v in names.items())
            and len(set(names.values())) == len(names)
            and set(names.values()) == new.keys()-old.keys(), "ambiguous rename")
    require(type(retain) is list and retain == sorted(k for k,v in old.items() if new.get(k)==v),
            "retained refs differ")
    require(old["refs/heads/main"] != new["refs/heads/main"], "unchanged main")

def check_private_inputs(inventory, reviewed, bundle, extra, pinned):
    """Check raw private bytes, returning only counts. Does not make a manifest."""
    import json
    require(tuple(map(digest,(inventory,reviewed,bundle,extra))) == pinned, "bytes differ")
    def unique(pairs):
        require(len(pairs)==len(dict(pairs)), "duplicate fields")
        return dict(pairs)
    data,names = [json.loads(blob,object_pairs_hook=unique) for blob in (inventory,reviewed)]
    require(data["authorized"] is False and names["authorized"] is False
            and data["repo"]["full_name"] == REPO and data["repo"]["default_branch"] == "main"
            and names["inventory_sha256"] == pinned[0] and data["backup_digest"] == pinned[2]
            and names["backup_digest"] == pinned[2] and names["evidence_digest"] == pinned[3],
            "private source mismatch")
    old,new = names["before"],names["after"]
    pairs = names["renames"]
    mapping = {r["old"]:r["new"] for r in pairs}
    require(len(mapping)==len(pairs) and all(old.get(r["old"])==r["old_oid"]
            and new.get(r["new"])==r["new_oid"] for r in pairs), "rename mismatch")
    retain = sorted(k for k,v in old.items() if new.get(k)==v)
    check_refs(dict(before=old,after=new,renames=mapping,retain=retain))
    rows = data["ref_comparisons"]
    require(len(rows)==len(old)==len(new) and all(mapping.get(r["before"],r["before"])==r["after"]
            and r["decision"] in ("pending","retain") and (r["decision"]!="retain" or r["before"] in retain)
            for r in rows) and old=={r["before"]:r["expected"] for r in rows}
            and new=={r["after"]:r["target"] for r in rows}, "unmapped records")
    return len(rows),len(mapping),sum(r["decision"]=="pending" for r in rows)


def match_inventory(raw, inventory):
    """Private input comparison only. Never convert a pending decision to authority."""
    bind(raw)
    m = decode(raw)
    require(digest(inventory) == m["inventory"], "inventory digest")
    import json
    def unique(pairs):
        require(len(pairs)==len(dict(pairs)), "duplicate fields")
        return dict(pairs)
    data = json.loads(inventory, object_pairs_hook=unique)
    require(data["authorized"] is False and data["repo"]["full_name"] == REPO
            and data["repo"]["default_branch"] == "main", "inventory scope")
    for key,field in (("backup","backup_digest"),("managed","managed_digest"),("releases","release_digest")):
        require(m[key] == data[field], "inventory mismatch")
    rows = data["ref_comparisons"]
    refs = m["refs"]
    require(len(rows) == len(refs["before"]) == len(refs["after"]), "incomplete inventory")
    require({r["before"]:r["expected"] for r in rows} == refs["before"]
            and {r["after"]:r["target"] for r in rows} == refs["after"]
            and all(refs["renames"].get(r["before"],r["before"]) == r["after"] for r in rows),
            "ref mapping differs")
    require(all(r["decision"] != "retain" or r["before"] in refs["retain"] for r in rows),
            "retain rule differs")
    return sum(r["decision"] == "pending" for r in rows)


class Record:
    def __init__(self, path, *, initialize=False):
        path = Path(path)
        if initialize:
            with path.open("xb"):
                pass
            path.chmod(0o600)
        self.db = sqlite3.connect(path.absolute().as_uri()+"?mode=rw", uri=True, timeout=0)
        self.db.execute("PRAGMA synchronous=FULL")
        if initialize:
            self.db.executescript("""
                CREATE TABLE observations(seq INTEGER PRIMARY KEY, events BLOB NOT NULL,
                    sampled INTEGER NOT NULL, elapsed INTEGER NOT NULL);
                CREATE TRIGGER preserve_update BEFORE UPDATE ON observations
                    BEGIN SELECT RAISE(ABORT,'immutable observation'); END;
                CREATE TRIGGER preserve_delete BEFORE DELETE ON observations
                    BEGIN SELECT RAISE(ABORT,'immutable observation'); END;
                CREATE TABLE claim(slot INTEGER PRIMARY KEY CHECK(slot=1), binding TEXT UNIQUE,
                   manifest BLOB NOT NULL, original BLOB NOT NULL, proof TEXT UNIQUE);
                CREATE TABLE seal(slot INTEGER PRIMARY KEY CHECK(slot=1), receipt TEXT NOT NULL, claim_hash TEXT NOT NULL, timing TEXT NOT NULL, observed_ms INTEGER NOT NULL);
            """)
        for table in ("claim", "seal", "observations"):
            self.db.execute("SELECT 1 FROM "+table+" LIMIT 1")

    def _sample(self, owner, *, reserve=False, binding=None, head=None):
        # Freeze the list before any verifier callback. The independent queue
        # supplies a continuous clock and all intervals, including retries.
        blob = canonical({"events":owner.pause_events()})
        events = decode(blob)["events"]
        closed = bool(events) and len(events) % 2 == 0
        if reserve:
            require(not closed, "no active pause")
        if closed:
            require(owner.verify_protected_merge(binding,canonical(events),head) is True,
                    "merge evidence")
        now = owner.monotonic_ms()
        elapsed = elapsed_ms(events,now,closed=closed)
        prior = self.db.execute(
            "SELECT events,sampled,elapsed FROM observations ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        if prior:
            old = decode(prior[0])["events"]
            require(now >= prior[1] and elapsed >= prior[2] and
                    canonical(events[:len(old)]) == canonical(old) and
                    (len(events)==len(old) or events[len(old)]["at"] >= prior[1]),
                    "changed or regressed pause history")
        else:
            require(reserve, "lost pause history")
        require(blob == canonical({"events":owner.pause_events()}), "pause changed while reading")
        self.db.execute("INSERT INTO observations(events,sampled,elapsed) VALUES(?,?,?)",
                        (blob,now,elapsed))
        return ("closed" if closed else "pending"), elapsed

    def reserve(self, raw, owner, *, expected_proof, staff_deadline):
        binding = bind(raw)
        m = decode(raw)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            require(owner.fenced() is True and owner.approved_manifest() == binding, "unapproved manifest")
            require(not self.db.execute("SELECT 1 FROM claim UNION SELECT 1 FROM seal").fetchone(), "spent")
            original = owner.read_original()
            require(type(original) is bytes and digest(original) == m["original"], "original drift")
            require(owner.read_installed_digest() == m["installed"] and
                    owner.read_policy_digest() == m["policy"], "state drift")
            require(owner.verify_histories(raw) is True and owner.verify_rollback(raw) is True,
                    "history or recovery unproved")
            proof = owner.verified_staff_proof(binding, m["journal"])
            hex_id(proof, 64)
            require(type(staff_deadline) is int and proof == expected_proof and
                    owner.clock() < staff_deadline <= m["expires"], "invalid Staff receipt")
            expected = m["refs"]["before"]
            require(owner.verify_inventory_and_dispositions(raw) is True, "unreviewed inventory")
            require(owner.read_refs() == expected and owner.read_original() == original and
                    owner.read_installed_digest() == m["installed"] and
                    owner.read_policy_digest() == m["policy"], "changed during review")
            self._sample(owner,reserve=True)
            require(owner.fenced() is True and owner.clock() < staff_deadline, "closed window")
            self.db.execute("INSERT INTO claim VALUES(1,?,?,?,?)",(binding, raw, original, proof))
            require(owner.fenced() is True and owner.read_refs() == expected
                    and owner.clock() < staff_deadline,
                    "reservation deadline")
            self._sample(owner,reserve=True)
            require(owner.clock() < staff_deadline and owner.fenced() is True and
                    owner.verified_staff_proof(binding,m["journal"]) == expected_proof, "late proof drift")
        return binding

    def _observe(self, binding, owner):
        row = self.db.execute("SELECT binding,manifest,original,proof FROM claim WHERE slot=1").fetchone()
        require(row and row[0] == binding == bind(row[1]), "unknown attempt")
        raw, proof = row[1], row[3]
        m = decode(raw)
        hex_id(proof,64)
        require(digest(row[2]) == m["original"] and owner.fenced() is True
                and owner.stopped() is True and owner.approved_manifest() == binding
                and owner.verified_staff_proof(binding,m["journal"]) == proof, "unconfirmed custody")
        refs = decode(canonical(owner.read_refs()))
        if refs == m["refs"]["before"]:
            return "spent-original", None
        cut = m["refs"]["after"]
        main = "refs/heads/main"
        if main not in refs or dict(refs, **{main:cut[main]}) != cut:
            return "reconcile-ref-set", None
        hex_id(refs[main])
        require(refs[main] != m["refs"]["before"][main], "old main")
        terminal = owner.terminal_digest(binding)
        hex_id(terminal,64)
        require(owner.verify_cut(raw, proof, terminal) is True and
                owner.verify_successors(raw, cut[main], refs[main]) is True and
                owner.verify_terminal(binding, proof, terminal, canonical(cut)) is True
                and owner.read_refs() == refs and owner.stopped() is True
                and owner.fenced() is True, "unverified terminal state")
        return "verified", (proof,terminal,refs,raw)

    def reconcile(self, binding, owner):
        return self._observe(binding,owner)[0]

    def seal(self, binding, owner):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state, details = self._observe(binding,owner)
            require(state == "verified", "not complete")
            proof,receipt,refs,raw = details
            m = decode(raw)
            claim = digest(canonical([binding,proof,receipt,m["refs"]["after"]]))
            prior = self.db.execute("SELECT receipt,claim_hash FROM seal").fetchone()
            require(not prior or prior == (receipt,claim), "changed receipt")
            require(owner.terminal_digest(binding) == receipt and
                    owner.verified_staff_proof(binding,m["journal"]) == proof
                    and owner.approved_manifest() == binding, "changed evidence")
            require(owner.read_refs()==refs and owner.stopped() is True and owner.fenced() is True,
                    "late drift")
            for _ in range(2):
                timing, elapsed = self._sample(owner,binding=binding,head=refs["refs/heads/main"])
                require(self.db.execute("SELECT binding,manifest,proof FROM claim").fetchone()
                        == (binding,raw,proof), "stored proof changed")
                self.db.execute("""
                    INSERT INTO seal VALUES(1,?,?,?,?)
                    ON CONFLICT(slot) DO UPDATE SET
                        timing=excluded.timing, observed_ms=excluded.observed_ms
                    WHERE seal.receipt=excluded.receipt AND seal.claim_hash=excluded.claim_hash
                      AND seal.observed_ms<=excluded.observed_ms
                """,(receipt,claim,timing,elapsed))
                require(self.db.execute("SELECT receipt,claim_hash,timing,observed_ms FROM seal").fetchone()
                        == (receipt,claim,timing,elapsed), "seal readback differs")
                require(owner.fenced() is True and owner.stopped() is True and owner.read_refs()==refs,
                        "lost custody")
        return receipt
