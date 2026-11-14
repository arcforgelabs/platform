#!/usr/bin/env python3
"""Exit 0 when Wazuh's global.db holds an agent row for NAME, 1 when it does
not, 2 when the database cannot be read. Read-only; prints the answer only.

Why (#1157): keys are made with manage_agents while authd is off. On a
master node wazuh-modulesd copies client.keys into global.db only when the
manager starts, so a key made later never reaches global.db: the agent
sends events but shows "Unknown", and wazuh-db logs group and sync_status
errors for it every 20 s.

    wazuh-db-has-agent.py NAME [DB]
"""
import sqlite3
import sys


def main(argv):
    if len(argv) not in (1, 2) or not argv[0]:
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    path = argv[1] if len(argv) == 2 else "/var/ossec/queue/db/global.db"
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
        try:
            row = con.execute("SELECT id FROM agent WHERE name = ? AND id > 0", (argv[0],)).fetchone()
        finally:
            con.close()
    except sqlite3.Error as error:
        print(f"cannot read {path}: {error}", file=sys.stderr)
        return 2
    print(f"{argv[0]}: {'in' if row else 'NOT in'} wazuh-db")
    return 0 if row else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
