"""Ask the local staff-only Copilot using the selected synthetic Chatwoot identity."""
import http.client
import json
import socket
import sys


def ask(staff, conversation, question):
    conn = http.client.HTTPConnection("localhost", timeout=155)
    conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    conn.sock.settimeout(155)
    try:
        conn.sock.connect("/run/arc-support-lab/hooks/copilot.sock")
        conn.request("POST", "/ask", json.dumps(dict(conversation=conversation, question=question)),
                     {"Authorization": "Bearer " + staff["token"], "Content-Type": "application/json"})
        result = conn.getresponse()
        if result.status != 200:
            raise RuntimeError("Local Copilot refused")
        return json.load(result)["answer"]
    finally:
        conn.close()


if __name__ == "__main__":
    profile = json.loads(sys.stdin.readline())
    user = next(s for s in profile["staff"] if s["name"].split()[0].lower() == sys.argv[1].lower())
    question = input()
    print(ask(user, int(sys.argv[2]), question))
