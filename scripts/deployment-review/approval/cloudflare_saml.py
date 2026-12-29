"""Cloudflare SAML for approval.review only. The owner must atomically claim assertion."""
import base64
import hashlib
import json
import re
import time
from urllib.parse import urlencode
from onelogin.saml2.authn_request import OneLogin_Saml2_Authn_Request
from onelogin.saml2.constants import OneLogin_Saml2_Constants as C
from onelogin.saml2.response import OneLogin_Saml2_Response
from onelogin.saml2.settings import OneLogin_Saml2_Settings
from onelogin.saml2.utils import OneLogin_Saml2_Utils as U
from .review import Identity, GROUP, ACS, ENTITY, ORIGIN

A = "{urn:oasis:names:tc:SAML:2.0:assertion}"
P = "{urn:oasis:names:tc:SAML:2.0:protocol}"
TEAM = "https://arcforgelabs.cloudflareaccess.com"


def check(ok):
    if not ok:
        raise ValueError("Cloudflare review denied")


def fingerprint(issuer, value):
    return hashlib.sha256(json.dumps([issuer, value], separators=(",", ":")).encode()).hexdigest()


def one(node, path):
    items = node.findall(path)
    check(len(items) == 1)
    return items[0]


class Cloudflare:
    def __init__(self, audience, certificate):
        # Both inputs are independently installed from this app's reviewed metadata.
        check(re.fullmatch("[0-9a-f]{64}", audience))
        self.issuer = TEAM + "/" + audience
        self.url = TEAM + "/cdn-cgi/access/sso/saml/" + audience
        self.settings = OneLogin_Saml2_Settings({
            "strict": True, "debug": False,
            "sp": {"entityId": ENTITY, "NameIDFormat": C.NAMEID_EMAIL_ADDRESS,
                   "assertionConsumerService": {"url": ACS, "binding": C.BINDING_HTTP_POST}},
            "idp": {"entityId": self.issuer, "x509cert": certificate,
                    "singleSignOnService": {"url": self.url, "binding": C.BINDING_HTTP_REDIRECT}},
            "security": {"wantMessagesSigned": True, "wantAssertionsSigned": True,
                         "rejectDeprecatedAlgorithm": True, "requestedAuthnContext": False,
                         "wantXMLValidation": True, "allowRepeatAttributeName": False}})

    def redirect(self, request):
        check(re.fullmatch("_[0-9a-f]{64}", request))
        class BoundRequest(OneLogin_Saml2_Authn_Request):
            def _generate_request_id(self):
                return request
        return self.url + "?" + urlencode({"SAMLRequest": BoundRequest(self.settings).get_request()})

    def verify(self, response, request, acs, entity):
        try:
            check((acs, entity) == (ACS, ENTITY) and re.fullmatch("_[0-9a-f]{64}", request))
            check(isinstance(response, str) and 0 < len(response) <= 131072)
            base64.b64decode(response, validate=True)
            saml = OneLogin_Saml2_Response(self.settings, response)
            root = saml.document
            check(root.tag == P+"Response" and not saml.encrypted and not root.getroottree().docinfo.doctype)
            check(root.get("Destination") == ACS and root.get("InResponseTo") == request)
            check(saml.is_valid({"https":"on", "http_host":ORIGIN[8:], "server_port":"443",
                                 "script_name":"/saml/acs"}, request_id=request))
            assertion = one(root, A+"Assertion")
            check(assertion.get("ID") and assertion.get("ID") == saml.get_assertion_id())
            for node in (root, assertion):
                check(one(node, A+"Issuer").text == self.issuer)
            conditions = one(assertion, A+"Conditions")
            restriction = one(conditions, A+"AudienceRestriction")
            check(one(restriction, A+"Audience").text == ENTITY)
            sub = one(assertion, A+"Subject")
            email = one(sub, A+"NameID")
            check(email.get("Format") == C.NAMEID_EMAIL_ADDRESS and email.text == saml.get_nameid())
            check(re.fullmatch(r"[a-zA-Z0-9._+-]+@arcforge[.]au", email.text))
            confirm = one(sub, A+"SubjectConfirmation")
            check(confirm.get("Method") == C.CM_BEARER)
            data = one(confirm, A+"SubjectConfirmationData")
            check(data.get("Recipient") == ACS and data.get("InResponseTo") == request)
            now = time.time()
            until = min(U.parse_SAML_to_time(n.attrib["NotOnOrAfter"]) for n in (conditions, data))
            session = saml.get_session_not_on_or_after()
            if session is not None:
                until = min(until, session)
            for n in (conditions, data):
                if "NotBefore" in n.attrib:
                    check(U.parse_SAML_to_time(n.attrib["NotBefore"]) <= now)
            check(now < until and saml.get_attributes().get("groups") == [GROUP])
            return Identity(request, fingerprint(self.issuer, assertion.get("ID")),
                            fingerprint(self.issuer, email.text.lower()), (GROUP,), int(until))
        except Exception:
            raise ValueError("Cloudflare review denied") from None
