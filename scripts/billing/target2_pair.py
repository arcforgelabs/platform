"""One outbound Target 2 exchange. No listener, CLI, sends on import or replays."""
import contextlib
import functools
import http.client
import json
import os
import stat
import re
import time
import uuid

PROJECT = "proj_1b1wJsNyXWbtiw1oTSPvnDE8"
MODEL = "gpt-6-luna"
LIMIT = 512
HOST = "platform.arcforge.au"
PATH = {"box": "/api/target2/box-pair", "gateway": "/api/runner/target2-pair"}


class Closed(Exception):
    pass


def require(ok):
    if not ok:
        raise Closed("Target 2 connection unavailable")


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", value))
    return value


def text(value):
    require(isinstance(value, str) and value.strip() and len(value.encode()) <= 32768)
    return value


def active(pin):
    require(pin["account_id"] == "cmanat" and pin["sku"] == "personal"
            and identifier(pin["order_id"]) != identifier(pin["hold"])
            and re.fullmatch("[0-9a-f]{40}", pin["candidate"])
            and type(pin["start"]) is int and type(pin["expires"]) is int
            and 2760 <= pin["expires"] - pin["start"] <= 3600
            and pin["start"] <= time.time() < pin["expires"])


def connect(url, **kwargs):
    import websocket
    return websocket.create_connection(url, **kwargs)


def receive(peer):
    message = peer.recv()
    require(type(message) is str and len(message.encode()) <= 65536)
    return json.loads(message)


def send(peer, op, rid, body):
    wire = json.dumps(dict(op=op, id=identifier(rid), text=text(body)),
                      separators=(",", ":"), ensure_ascii=False)
    require(len(wire.encode()) <= 65536)
    peer.send(wire)


@contextlib.contextmanager
def session(side, pin, credentials, *, dial=connect):
    # A handshake failure may carry response headers. Never propagate them.
    try:
        active(pin)
        require(set(credentials) == {"client_id", "client_secret"}
                and all(re.fullmatch(r"[a-zA-Z0-9._-]{12,256}", v) for v in credentials.values()))
        headers = {"CF-Access-Client-Id": credentials["client_id"],
                   "CF-Access-Client-Secret": credentials["client_secret"]}
        with contextlib.closing(dial("wss://" + HOST + PATH[side], header=headers,
                                      suppress_origin=True, redirect_limit=0, timeout=10,
                                      http_no_proxy=[HOST])) as peer:
            require(peer.getstatus() == 101 and peer.getsubprotocol() is None)
            peer.settimeout(75)
            require(receive(peer) == dict(op="ready", order=pin["order_id"], hold=pin["hold"],
                                          candidate=pin["candidate"], expires=1000 * pin["expires"]))
            active(pin)
            yield peer
            return
    except Exception:
        pass
    raise Closed("Target 2 exchange stopped")


def private_call(fn):
    # Keep even exception chains from exporting upstream request details.
    @functools.wraps(fn)
    def call(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:
            pass
        raise Closed("Target 2 exchange stopped")
    return call


@private_call
def box(pin, credentials, prompt, *, dial=connect):
    # One operation. The gateway admits only one dispatch across all IDs.
    rid = str(uuid.uuid4())
    with session("box", pin, credentials, dial=dial) as peer:
        send(peer, "respond", rid, prompt)
        reply = receive(peer)
        require(set(reply) == {"id", "op", "text"} and reply["op"] == "reply" and reply["id"] == rid)
        active(pin)
        return text(reply["text"])


def prepare(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS target2_call (
            slot INTEGER PRIMARY KEY CHECK(slot=1), scope TEXT NOT NULL, grant_id TEXT NOT NULL,
            request_id TEXT UNIQUE NOT NULL, reservation TEXT UNIQUE NOT NULL, allocated_e8 INTEGER NOT NULL CHECK(allocated_e8>0), submitted INTEGER NOT NULL,
            project TEXT NOT NULL, key_id TEXT NOT NULL, model TEXT NOT NULL,
            provider_request TEXT UNIQUE, generation TEXT UNIQUE, input_tokens INTEGER,
            output_tokens INTEGER, cached INTEGER)""")


def custody(runtime, project, key_id):
    # Independent route verification binds the owner-approved provider ID.
    # No caller-selected path or credential fallback.
    p = runtime.pin
    active(p)
    require(project == PROJECT == p["ai_project"] and key_id == p["ai_key_id"])
    runtime.wallet.private_route(p["hold"], "cmanat", "installed")
    path = "/etc/arcforge/secrets/platform/billing/payg-test-inference"
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        require(stat.S_ISREG(meta.st_mode) and stat.S_IMODE(meta.st_mode) == 0o600
                and meta.st_uid == 0 and meta.st_nlink == 1 and meta.st_size <= 410)
        raw = stream.read(411)
        require(len(raw) == meta.st_size)
        key = raw.removesuffix(b"\n").decode("ascii")
        require(re.fullmatch(r"sk-proj-[A-Za-z0-9_-]{20,400}", key))
        return key


def reserve(runtime, grant, rid, model, size, limit, quote):
    # The one-hour wallet already holds the entire trial allocation. Assign
    # the sole model dispatch its remainder, leaving a full hour of compute.
    p = runtime.pin
    require(runtime.db.in_transaction and model == MODEL and limit == LIMIT
            and identifier(rid) and 0 < size <= 32768)
    encoded, target, stop, settled = runtime.wallet._row()
    require(target == "cmanat" and stop is None and settled is None
            and json.loads(encoded)[-1] == grant and 0 < p["hourly_e8"] < p["hold_e8"])
    runtime.wallet.check_active(p["hold"], target)
    # Require the authenticated pricing adapter before claiming a dispatch.
    # Input is a UTF-8 byte bound. The adapter must include model overhead.
    maximum = quote(runtime, grant, rid, model, size, limit)
    require(type(maximum) is int and 0 < maximum <= p["hold_e8"] - p["hourly_e8"])
    return str(uuid.uuid4()), maximum


def responses(key, prompt):
    # Fixed provider, method, operation and model. No redirect or retry.
    require(re.fullmatch(r"sk-proj-[A-Za-z0-9_-]{20,400}", key))
    with contextlib.closing(http.client.HTTPSConnection("api.openai.com", timeout=45)) as client:
        client.request("POST", "/v1/responses", json.dumps(dict(
            model=MODEL, input=text(prompt), max_output_tokens=LIMIT, store=False)),
            {"Content-Type": "application/json", "Authorization": "Bearer " + key, "OpenAI-Project": PROJECT})
        result = client.getresponse()
        require(result.status == 200 and result.headers.get_content_type() == "application/json")
        raw = result.read(1048577)
        require(len(raw) <= 1048576)
        return result.getheader("x-request-id"), json.loads(raw)


def observation(provider, result):
    require(re.fullmatch("[A-Za-z0-9_-]{6,150}", provider)
            and result["object"] == "response" and result["status"] == "completed"
            and result["error"] is None and result["model"] == MODEL
            and re.fullmatch("resp_[A-Za-z0-9_-]{1,150}", result["id"]))
    usage = result["usage"]
    incoming, outgoing, total = (usage[k] for k in ("input_tokens", "output_tokens", "total_tokens"))
    cached = usage["input_tokens_details"]["cached_tokens"]
    require(all(type(n) is int and 0 <= n <= 2**31-1 for n in (incoming, outgoing, total, cached))
            and cached <= incoming and incoming + outgoing == total and 0 < outgoing <= LIMIT)
    messages = [item for item in result["output"] if item["type"] != "reasoning"]
    reply, = messages
    require(reply["type"] == "message" and reply["role"] == "assistant" and reply["status"] == "completed")
    part, = reply["content"]
    require(part["type"] == "output_text")
    return (provider, result["id"], incoming, outgoing, cached), text(part["text"])


@private_call
def gateway(runtime, credentials, quote, custody=custody, *, dial=connect, post=responses):
    """Reserve under the private wallet lock. Ambiguous outcomes keep the hold."""
    p, db, wallet = runtime.pin, runtime.db, runtime.wallet
    require(p["ai_project"] == PROJECT and re.fullmatch("(?!sk-)[a-zA-Z0-9_-]{6,128}", p["ai_key_id"]))
    with session("gateway", p, credentials, dial=dial) as peer:
        ask = receive(peer)
        require(set(ask) == {"id","op","text"} and ask["op"] == "respond")
        rid, prompt = identifier(ask["id"]), text(ask["text"])
        active(p)
        wallet.private_route(p["hold"], "cmanat", "installed")
        encoded, target, stop, settled = wallet._row()
        require(encoded and target == "cmanat" and stop is None and settled is None)
        grant = identifier(json.loads(encoded)[-1])
        require(not db.in_transaction and wallet._funds() == encoded)
        active(p)
        with db:
            db.execute("BEGIN IMMEDIATE")
            require(db.execute("SELECT 1 FROM target2_call").fetchone() is None)
            wallet.check_active(p["hold"], target)
            reservation, maximum = reserve(runtime, grant, rid, MODEL, len(prompt.encode()), LIMIT, quote)
            require(db.in_transaction)
            db.execute("""INSERT INTO target2_call(slot,scope,grant_id,request_id,reservation,allocated_e8,submitted,project,key_id,model)
                         VALUES(1,?,?,?,?,?,?,?,?,?)""", (runtime.digest,grant,rid,reservation,maximum,int(time.time()),PROJECT,p["ai_key_id"],MODEL))
        # The durable single-use claim precedes even a lost provider reply.
        key = custody(runtime, PROJECT, p["ai_key_id"])
        wallet.private_route(p["hold"], target, "installed")
        wallet.check_active(p["hold"], target)
        row, reply = observation(*post(key, prompt))
        del key
        with db:
            changed = db.execute("""UPDATE target2_call SET provider_request=?,generation=?,input_tokens=?,
                         output_tokens=?,cached=? WHERE slot=1 AND scope=? AND request_id=? AND reservation=?
                         AND grant_id=? AND provider_request IS NULL""", (*row,runtime.digest,rid,reservation,grant))
            require(changed.rowcount == 1)
        active(p)
        wallet.check_active(p["hold"],target)
        send(peer,"reply",rid,reply)
