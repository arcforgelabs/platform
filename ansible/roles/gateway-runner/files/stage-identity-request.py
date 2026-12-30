"""Single Cloudflare Access identity request per systemd socket connection."""
import http.client
import json
import re
import ssl
import sys

TEAM = "arcforgelabs.cloudflareaccess.com"
RESOURCE = "/cdn-cgi/access/get-identity"
MAX = 131072


def identity(line):
    if not re.fullmatch(rb"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\n", line) or len(line)>32768:
        raise ValueError("invalid assertion")
    # No caller-selected origin, verb, path, headers, redirects or system proxy.
    conn = http.client.HTTPSConnection(TEAM,timeout=6,context=ssl.create_default_context())
    try:
        conn.request("GET",RESOURCE,headers={"Cookie":"CF_Authorization="+line[:-1].decode("ascii")})
        response=conn.getresponse()
        if response.status!=200:
            raise ValueError("identity unavailable")
        body=response.read(MAX+1)
        if len(body)>MAX or not isinstance(json.loads(body),dict):
            raise ValueError("invalid identity")
        return body
    finally:
        conn.close()


if __name__=="__main__":
    try:
        line=sys.stdin.buffer.readline(32769)
        if line==b"health\n":
            conn=http.client.HTTPSConnection(TEAM,timeout=6,context=ssl.create_default_context())
            conn.connect()
            conn.close()
            sys.stdout.buffer.write(b"ready\n")
        else:
            sys.stdout.buffer.write(identity(line))
    except Exception:
        sys.exit(1)
