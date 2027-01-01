"""Fixed, non-executable receipt writer for the attended setup owner only."""
import os
import stat
from pathlib import Path
from reset_types import canonical, digest, hex_id, require
from reset_provision import verification

ROOT = Path("/var/lib/platform-operator-journal/samuel-history")


def append(name, data, locked):
    require(name in ("provision-start.json", "provisioned.json") and locked() is True, "lost authority")
    for parent in (ROOT, *ROOT.parents):
        st = parent.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
                "unsafe directory")
    require(os.geteuid() == 0 and stat.S_IMODE(ROOT.stat().st_mode) == 0o700, "private directory required")
    directory = os.open(ROOT, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        require(os.path.samestat(os.fstat(directory), ROOT.lstat()) and locked() is True, "directory changed")
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        with os.fdopen(fd, "wb") as out:
            require(out.write(data) == len(data), "incomplete receipt")
            out.flush()
            os.fsync(out.fileno())
        os.fsync(directory)
        require(locked() is True and (ROOT/name).read_bytes() == data, "reconcile receipt")
    finally:
        os.close(directory)


class Ceremony:
    """Do not accept source, identity, settings or grants from the publisher."""
    def __init__(self, owner, desired):
        self.owner = owner
        self.desired = desired
        self.source = owner.verified_installed_source()
        hex_id(self.source)
        self.holder = digest(canonical(owner.independent_staff_subject()))
        claims = desired[1]["bound_claims"]
        require(claims["sub"] == claims["gateway_history_holder"] and
                digest(canonical(claims["sub"])) == self.holder, "wrong holder")
        self.settings = digest(canonical(desired))
        self.start = canonical(dict(source=self.source, holder=self.holder, settings=self.settings))
        self.started = False

    def locked(self):
        return (self.owner.locked() is True and self.owner.verified_installed_source() == self.source
                and self.owner.setup_authorized(self.source,self.holder,self.settings) is True
                and self.owner.locked() is True)

    def verified_source_and_subject(self, requested):
        return (requested == self.settings and self.locked()
                and digest(canonical(self.owner.independent_staff_subject())) == self.holder)

    def begin_once(self):
        require(not self.started and not os.path.lexists(ROOT/"provisioned.json"), "already configured")
        append("provision-start.json", self.start, self.locked)
        self.started = True
        return True

    def record_configuration(self, record):
        require(self.started and self.verified_source_and_subject(self.settings)
                and (ROOT/"provision-start.json").read_bytes() == self.start
                and canonical(record) == canonical(verification(record["accessor"], self.desired)),
                "unverified configuration")
        append("provisioned.json", canonical(dict(record,source=self.source,holder=self.holder)), self.locked)
        self.started = False
        return True


def corroborate_subject(rows, journal, source, plan, checked):
    """Only corroborate identity. Never pass any prior grant to the switch."""
    from reset_receiver import UUID
    from reset_types import HOST
    hex_id(source)
    require(checked == "no-op" and journal and len(rows) == 2, "missing readback")
    start, end = rows
    require(start["event"] == "start" and end["event"] == "end" and
            end["result"] == "done" and type(end["exit"]) is int and end["exit"] == 0,
            "incomplete installation")
    require(all(r["target"] == HOST and r["source"] == source and r["journal"] == journal and
                not any(k in r for k in ("operation","recovery_of","retry_of")) for r in rows),
            "different installation")
    require(all(start[k] == end[k] for k in ("job","staff_subject","proof_sha256"))
            and UUID.fullmatch(start["job"]) and UUID.fullmatch(start["staff_subject"]),
            "inconsistent holder")
    hex_id(start["proof_sha256"],64)
    def value(address):
        row, = [r for r in plan["resource_changes"] if r["address"] == address]
        change = row["change"]
        require(row["mode"] == "managed" and change["actions"] == ["no-op"] and
                canonical(change["before"]) == canonical(change["after"]) and
                change["after"]["realm_id"] == "staff", "different Staff record")
        return change["after"]
    user = value('keycloak_user.staff["samuel"]')
    client = value("keycloak_openid_client.gateway_history[0]")
    mapper = value('keycloak_openid_hardcoded_claim_protocol_mapper.gateway_history["gateway_history_holder"]')
    require(user["username"] == "samuel" and user["enabled"] is True and
            client["client_id"] == "openbao-gateway-history" and client["id"] and
            mapper["client_id"] == client["id"] and mapper["claim_name"] == "gateway_history_holder"
            and start["staff_subject"] == user["id"] == mapper["claim_value"], "identity mismatch")
    return user["id"]
