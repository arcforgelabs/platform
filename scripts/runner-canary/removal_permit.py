"""Durable once-only reservation for the independently approved pilot removal."""
from pathlib import Path
import re
from uuid import UUID

from pilot_removal import digest, require
from writer import PostgresPermit, require_pilot_access


class RemovalPermit(PostgresPermit):
    def __init__(self, *, credentials, created, observed):
        # Use the hosted writer profile produced by github_writer.pg_environment.
        require(credentials.is_absolute())
        super().__init__(Path("/usr/bin/psql"), {
            "PATH": "/usr/bin:/bin", "PGSERVICE": "canary",
            "PGSERVICEFILE": str(credentials / "writer-service"),
            "PGPASSFILE": str(credentials / "writer-password"),
        })
        access = {key:created[key] for key in ("account", "slot", "grant")}
        require_pilot_access(access, **access)
        self.grant = access["grant"]
        self.effect = observed["effect"]
        require(str(UUID(self.effect)) == self.effect and UUID(self.effect).int)

    def __call__(self, once, approval):
        require(once == digest(["remove", self.grant, self.effect])
                and re.fullmatch("[0-9a-f]{64}", approval))
        return self._request("""
            SELECT runner_canary.reserve_removal(:'grant'::uuid, :'effect'::uuid, :'approval');
        """, grant=self.grant, effect=self.effect, approval=approval)
