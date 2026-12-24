"""Convert ClawRouter USD nanos with the same daily rate as wallet settlement."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(__file__))
import daily_fx

with sqlite3.connect("/var/lib/arc-billing/inference-fx.db") as db:
    at = int(sys.argv[2])
    rate = daily_fx.lookup(db, at) if at else daily_fx.pin(db)
    print(daily_fx.aud_e8(int(sys.argv[1]), rate, ceiling=not at))
