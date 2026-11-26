#!/usr/bin/env python3
"""Customer isolation gate (Deploy #1515): this box cannot reach another customer's data.

Runs on a customer box as the OpenClaw user, only in platform-customer-gateway
sandbox-test. Read-only: it lists at most one object name and never prints it.

1. Storage: the box's own R2 key (~/.arcforge/secrets.json, the key its backups
   use) lists its own bucket. That proves the key works. The same key is then
   refused on every other customer's backup bucket and on each Arc Forge bucket
   given with --other-bucket.
2. Web door: every other customer box's chat name, asked with no sign-in,
   answers with the Cloudflare Access sign-in page (a redirect to
   *.cloudflareaccess.com). Any other answer, a refusal too, fails: a refusal
   may come from the box itself, with no Access app in front of it.

Every box in customers/ must be built: a box with no bucket or name yet gives
an unclear answer, and the gate fails safe.

The last output line is one JSON object: {"result": "ok", ...} or
{"result": "failed", "reason": ...}. It holds bucket and host names only, never
a key, an object name or a page body.
"""
import argparse
import datetime
import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

SECRETS = os.path.expanduser("~/.arcforge/secrets.json")
EMPTY = hashlib.sha256(b"").hexdigest()
DENIED = (401, 403)
TIMEOUT = 20


class Failed(Exception):
    pass


def storage_key(path: str) -> tuple:
    with open(path) as f:
        offsite = json.load(f)["storage"]["offsite"]
    key_id, secret = offsite.get("accessKeyId"), offsite.get("secretAccessKey")
    if not (isinstance(key_id, str) and key_id and isinstance(secret, str) and secret):
        raise Failed("the box has no offsite storage key")
    return key_id, secret


def _sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def list_request(endpoint: str, bucket: str, key_id: str, secret: str, now: datetime.datetime) -> urllib.request.Request:
    """A signed S3 ListObjectsV2 for one object name (AWS Signature Version 4, R2 region auto)."""
    host = urllib.parse.urlsplit(endpoint).netloc
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    path = "/" + urllib.parse.quote(bucket, safe="")
    query = "list-type=2&max-keys=1"
    signed = "host;x-amz-content-sha256;x-amz-date"
    canonical = "\n".join(["GET", path, query, f"host:{host}", f"x-amz-content-sha256:{EMPTY}",
                           f"x-amz-date:{amz_date}", "", signed, EMPTY])
    scope = f"{day}/auto/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = _sign(("AWS4" + secret).encode(), day)
    for part in ("auto", "s3", "aws4_request"):
        k = _sign(k, part)
    signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    return urllib.request.Request(endpoint + path + "?" + query, method="GET", headers={
        "x-amz-content-sha256": EMPTY, "x-amz-date": amz_date,
        "Authorization": f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={signed}, Signature={signature}"})


def status(opener, request) -> tuple:
    """The HTTP status and Location of one request. The body is never read."""
    try:
        with opener.open(request, timeout=TIMEOUT) as r:
            return r.status, r.headers.get("Location", "")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", "") if e.headers else ""
    except (urllib.error.URLError, OSError) as e:
        raise Failed(f"no answer from {urllib.parse.urlsplit(request.full_url).netloc}: {type(e).__name__}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def door_closed(code: int, location: str) -> bool:
    # Only the Access sign-in redirect counts. A 401 or 403 can be the box's
    # own Gateway answering (trusted-proxy mode) with no Access app in front.
    host = urllib.parse.urlsplit(location).hostname or ""
    return code in (301, 302, 303, 307, 308) and host.endswith(".cloudflareaccess.com")


def main(argv: list, opener=None, now=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--account-id", required=True, help="Cloudflare account of the R2 buckets")
    p.add_argument("--own-bucket", required=True)
    p.add_argument("--other-bucket", action="append", default=[])
    p.add_argument("--other-host", action="append", default=[])
    p.add_argument("--secrets", default=SECRETS)
    p.add_argument("--endpoint", help="R2 endpoint (default https://<account>.r2.cloudflarestorage.com)")
    a = p.parse_args(argv)
    opener = opener or urllib.request.build_opener(NoRedirect)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    endpoint = (a.endpoint or f"https://{a.account_id}.r2.cloudflarestorage.com").rstrip("/")
    try:
        others = [b for b in dict.fromkeys(a.other_bucket) if b != a.own_bucket]
        if not others:
            raise Failed("no other bucket to try, so nothing is proved")
        key_id, secret = storage_key(a.secrets)
        code, _ = status(opener, list_request(endpoint, a.own_bucket, key_id, secret, now))
        if code != 200:
            raise Failed(f"the box's own key cannot list its own bucket {a.own_bucket} (HTTP {code}), so a refusal proves nothing")
        for bucket in others:
            code, _ = status(opener, list_request(endpoint, bucket, key_id, secret, now))
            if 200 <= code < 300:
                raise Failed(f"the box's key lists another bucket: {bucket}")
            if code not in DENIED:
                raise Failed(f"unclear answer for bucket {bucket}: HTTP {code}")
        hosts = list(dict.fromkeys(a.other_host))
        for host in hosts:
            code, location = status(opener, urllib.request.Request(f"https://{host}/", method="GET"))
            if not door_closed(code, location):
                raise Failed(f"another box's door answers with no sign-in: {host} (HTTP {code})")
        print(json.dumps({"result": "ok", "own_bucket": a.own_bucket, "buckets_refused": others,
                          "doors_closed": hosts}))
        return 0
    except (Failed, OSError, ValueError, KeyError, TypeError) as e:
        print(json.dumps({"result": "failed", "reason": str(e) if isinstance(e, Failed) else type(e).__name__}))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
