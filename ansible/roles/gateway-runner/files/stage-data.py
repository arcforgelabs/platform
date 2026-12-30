"""Unprivileged copy and reconciliation. The scheduler stays off."""
import ctypes
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing

HOME=Path("/var/lib/launch-2835")
STATE=HOME/"verified/snapshot/state"
OTHER=HOME/"history-2835"
OLD=HOME/"retained-machine/openclaw.sqlite"


def insist(ok):
    if not ok:
        raise ValueError("history invariant")


def connect(path, mode="ro"):
    insist(path.resolve(strict=True)==path and path.is_file())
    db=sqlite3.connect(path.as_uri()+"?mode="+mode,uri=True)
    db.execute("pragma trusted_schema=off")
    return db


def one(db,query,*args):
    (v,),=db.execute(query,args)
    return v


def profile(state):
    primary,=[p.name for p in (state/"agents").iterdir()
              if (p/"agent/codex-home/thread_history_1.sqlite").is_file()]
    image=state/"workspace-main/avatars/avatar.jpg"
    insist(image.resolve(strict=True)==image and image.stat().st_size==181736)
    insist((state/"workspace-main/IDENTITY.md").is_file())
    return primary


def copy_jobs(old,live,primary):
    key=str(STATE/"cron/jobs.json")
    src=one(old,"SELECT DISTINCT store_key FROM cron_jobs")
    insist(src.endswith("/cron/jobs.json") and src.startswith("/home/"))
    for table in ("session_groups","cron_jobs"):
        insist(one(live,"SELECT count(*) FROM "+table)==0)
        insist(list(old.execute("pragma table_info("+table+")"))==
               list(live.execute("pragma table_info("+table+")")))
    groups=list(old.execute("SELECT name,position,created_at,cwd,worktree FROM session_groups"))
    insist(len(groups)==10 and all(row[-2:]==(None,None) for row in groups))
    live.executemany("INSERT INTO session_groups(name,position,created_at,cwd,worktree) VALUES(?,?,?,?,?)",groups)
    jobs=list(old.execute("SELECT job_id,declaration_key,owner_agent_id,name,description,agent_id,"
                          "payload_kind,job_json,sort_order,updated_at FROM cron_jobs"))
    insist(len(jobs)==14)
    for jid,declaration,owner,name,desc,agent,kind,raw,pos,stamp in jobs:
        obj=json.loads(raw)
        insist(owner in (None,primary) and agent in (None,primary) and obj["id"]==jid)
        obj["enabled"]=False
        obj["state"]={}
        live.execute("""INSERT INTO cron_jobs(store_key,job_id,declaration_key,owner_agent_id,name,
                    description,enabled,agent_id,payload_kind,job_json,state_json,sort_order,updated_at)
                    VALUES(?,?,?,?,?,?,0,?,?,?,'{}',?,?)""",
                    (key,jid,declaration,owner,name,desc,agent,kind,json.dumps(obj),pos,stamp))
    return src.removesuffix("/cron/jobs.json")


def check_jobs(db):
    insist(one(db,"select count(*) from cron_jobs")==14)
    insist(one(db,"select count(*) from cron_jobs where enabled=0 and json_extract(job_json,'$.enabled')=0 "
               "and store_key=?",str(STATE/"cron/jobs.json"))==14)
    insist(one(db,"select count(*) from cron_run_receipts")==0)
    insist(one(db,"select count(*) from session_groups")>=10)


def check_sessions(agent):
    insist(one(agent,"select count(*) from session_nodes")>=232)
    insist(one(agent,"select count(*) from session_nodes where entry_valid=1")>=231)
    insist(one(agent,"select count(*) from transcript_events")>=249803)
    insist(one(agent,"select count(*) from memory_index_chunks")>0)


def prepare(state,source):
    primary=profile(state)
    with closing(connect(source)) as old, closing(connect(state/"state/openclaw.sqlite","rw")) as live:
        with live:
            prefix=copy_jobs(old,live,primary)
            check_jobs(live)
        insist(one(live,"pragma quick_check")=="ok")
    with closing(connect(state/"agents"/primary/"agent/openclaw-agent.sqlite","rw")) as agent:
        check_sessions(agent)
        with agent:
            for key,raw in agent.execute("select session_key,entry_json from session_nodes where entry_valid=1").fetchall():
                obj=json.loads(raw)
                changed=False
                for field in ("sessionRoot","spawnedCwd"):
                    value=obj.get(field)
                    if isinstance(value,str) and value.startswith(prefix+"/"):
                        rel=Path(value).relative_to(prefix)
                        insist(".." not in rel.parts)
                        obj[field]=str(STATE/rel)
                        changed=True
                if changed:
                    agent.execute("UPDATE session_nodes SET entry_json=? WHERE session_key=?",
                                  (json.dumps(obj,ensure_ascii=False),key))
        check_sessions(agent)
        insist(one(agent,"pragma quick_check")=="ok")


def exchange():
    # Atomic even on interruption. The supervisor compares directory identities.
    rc=ctypes.CDLL(None,use_errno=True).renameat2(-100,bytes(STATE),-100,bytes(OTHER),2)
    if rc:
        raise OSError(ctypes.get_errno(),"state exchange")


if __name__=="__main__":
    insist(os.getuid()!=0 and os.environ["HOME"]==str(HOME))
    if sys.argv[1]=="prepare":
        insist(not os.path.lexists(OTHER))
        subprocess.run(["/usr/bin/cp","-a","--reflink=auto","--",str(STATE),str(OTHER)],check=True)
        # SQLite may need private WAL bookkeeping even for a read-only query.
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in ("","-wal"):
                f=Path(str(OLD)+suffix)
                if suffix and not os.path.lexists(f):
                    continue
                insist(f.resolve(strict=True)==f and f.is_file())
                shutil.copyfile(f,Path(tmp)/f.name)
            prepare(OTHER,Path(tmp)/OLD.name)
    elif sys.argv[1]=="exchange":
        exchange()
    elif sys.argv[1]=="check":
        primary=profile(STATE)
        with closing(connect(STATE/"state/openclaw.sqlite")) as db:
            check_jobs(db)
        with closing(connect(STATE/"agents"/primary/"agent/openclaw-agent.sqlite")) as db:
            check_sessions(db)
    else:
        raise ValueError()
