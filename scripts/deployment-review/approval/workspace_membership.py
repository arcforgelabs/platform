"""Owner-only Google Directory lookup. Token provider is installed separately."""
import http.client
import json
import re
from urllib.parse import quote
from .cloudflare_saml import GROUP, check, fingerprint

SCOPE = "https://www.googleapis.com/auth/admin.directory.group.member.readonly"


def current_subject(issuer, group_id, email, user_id, get_token):
    """Use immutable IDs from owner records. Never take inputs from the review form."""
    check(re.fullmatch("[a-zA-Z0-9_-]{5,128}", group_id))
    check(re.fullmatch("[0-9]{10,32}", user_id))
    check(re.fullmatch(r"[a-z0-9._+-]+@arcforge[.]au", email))
    try:
        token = get_token(SCOPE)
        check(isinstance(token, str) and token and token.isascii() and token.isprintable())
        c = http.client.HTTPSConnection("admin.googleapis.com", timeout=4)
        try:
            path = "/admin/directory/v1/groups/" + quote(group_id, safe="")
            c.request("GET", path + "/members/" + user_id + "?fields=id,email,type,role,status",
                      headers={"Authorization": "Bearer " + token, "Cache-Control": "no-cache"})
            r = c.getresponse()
            check(r.status == 200)
            raw = r.read(16385)
            check(len(raw) <= 16384)
            m = json.loads(raw)
            check(m == dict(id=user_id, email=email, type="USER", role="MEMBER", status="ACTIVE"))
        finally:
            c.close()
        return fingerprint(issuer, email)
    except Exception:
        raise ValueError("Current approval membership unconfirmed") from None
