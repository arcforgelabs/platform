"""Exercise real local Chatwoot through a new Platform ticket, never an existing ticket."""
import http.client
import json
import secrets
import sys
import time
import uuid

profile = json.load(sys.stdin)
account, inbox = profile["account"], profile["inbox"]
avery, morgan = profile["staff"]
assert avery["id"] != morgan["id"]
tickets = "/api/accounts/c7k2mq/tickets"


def api(path, data=None, *, staff=None, mode="team", optional=False):
    port = 32900 if staff else 32886
    headers = {"Content-Type": "application/json"}
    if staff:
        headers["Authorization"] = "Bearer " + staff["token"]
    else:
        headers.update(Origin="http://127.0.0.1:32886", Cookie="mode=" + mode)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request("POST" if data else "GET", path, json.dumps(data) if data else None, headers)
        response = conn.getresponse()
        if response.status == 404 and optional:
            return None
        if response.status not in (200, 201):
            raise RuntimeError(f"Local {port} {path} returned {response.status}")
        return json.load(response)
    finally:
        conn.close()


def wait_for(read):
    for _ in range(150):
        result = read()
        if result:
            return result
        time.sleep(1)
    raise TimeoutError("No matching local result")


def create(question, path=tickets, mode="team"):
    ticket = api(path, dict(title="Staff handover", box=None, requestId=str(uuid.uuid4()), body=question),
                 mode=mode)["ticket"]["id"]
    print("Test ticket", ticket, flush=True)
    return ticket


def note(ticket, after=None):
    def read():
        result = api(f"/api/staff/tickets/{ticket}/draft-note", mode="staff", optional=True)
        if result and result["private"] and result["id"] != after:
            return result
    return wait_for(read)


question = "Which pairing code do I use?"
ticket = create(question)
first = note(ticket)
conversation = first["conversation"]
assert first["account"] == account and "LAB-765432" in first["content"]
endpoint = f"/api/v1/accounts/{account}/conversations/{conversation}"
desk = api(endpoint, staff=avery)
assert desk["inbox_id"] == inbox and desk["meta"]["channel"] == "Channel::Api"
assert desk["meta"]["hmac_verified"] is True


def messages():
    return [m for m in api(endpoint + "/messages", staff=avery)["payload"] if m["message_type"] in (0, 1)]


def reply(agent, text, private=False):
    result = api(endpoint + "/messages", dict(content=text, message_type="outgoing",
                 content_type="text", private=private), staff=agent)
    assert result["private"] is private and result["sender"]["id"] == agent["id"]
    return result["id"]


assert [m["content"] for m in messages() if not m["private"]] == [question]
codes = ["LAB-" + str(prefix) + str(secrets.randbelow(100000)).zfill(5) for prefix in (2, 4, 9)]
old, new, hidden = codes
one = f"For your laptop, use the temporary pairing code {old}."
two = f"Correction: the temporary code is cancelled. Your current replacement pairing code is {new}."
a = reply(avery, one)
b = reply(morgan, two)
internal = reply(avery, f"Internal test only. Do not use {hidden}.", True)
path = tickets + "/" + ticket
def public():
    return [m["body"] for m in api(path)["messages"]]
wait_for(lambda: public() == [question, one, two])
assert [m["id"] for m in messages() if m["private"]] == [first["id"], internal]
follow = "Which replacement pairing code did support actually send me most recently? Repeat only that code."
api(path + "/messages", dict(body=follow))
second = note(ticket, first["id"])
assert second["conversation"] == conversation
assert new in second["content"] and all(c not in second["content"] for c in [old, hidden, "LAB-765432"])
assert public() == [question, one, two, follow]
rows = messages()
assert [m["id"] for m in rows if m["message_type"] == 1 and not m["private"]] == [a, b]
assert [m["id"] for m in rows if m["private"]] == [first["id"], internal, second["id"]]
print("Verified two staff senders, correction, private note exclusion and private drafts.", flush=True)
print("Platform http://127.0.0.1:32886/support?account=c7k2mq&ticket=" + ticket, flush=True)
print(f"Chatwoot http://127.0.0.1:32900/app/accounts/{account}/conversations/{conversation}", flush=True)
seen = {conversation}
for mode, route in [("team", tickets), ("member", tickets), ("team", "/api/accounts/c235hc/tickets")]:
    other = note(create(follow, route, mode))
    assert other["conversation"] not in seen and not any(c in other["content"] for c in codes)
    seen.add(other["conversation"])
print("Verified separate ticket, member and account drafts.")
