"""Public catalogue + separately verified account terms for one sealed plan."""
from dataclasses import dataclass
from decimal import Decimal
from http.client import HTTPSConnection
import json
import re
import time

from stage_link import _public, require

REGION = "ap-southeast"
SIZE = "g6-nanode-1"
IMAGE = "linode/ubuntu26.04"


def _unique(items):
    row = dict(items)
    require(len(row) == len(items))
    return row


def _read(path):
    conn = HTTPSConnection("api.linode.com", timeout=4)
    try:
        conn.request("GET", "/v4/" + path, headers={"Accept": "application/json"})
        resp = conn.getresponse()
        require(resp.status == 200 and resp.headers.get_content_type() == "application/json")
        data = resp.read(262145)
        require(0 < len(data) <= 262144)
        return json.loads(data, parse_float=Decimal, object_pairs_hook=_unique)
    finally:
        conn.close()


def catalogue():
    plan = _read("linode/types/" + SIZE)
    require(plan["id"] == SIZE and plan["memory"] == 1024 and plan["disk"] == 25600
            and plan["vcpus"] == 1 and plan["transfer"] == 1000)
    overrides = [p for p in plan["region_prices"] if p["id"] == REGION]
    require(len(overrides) <= 1)
    rate = overrides[0] if overrides else plan["price"]
    require(rate["hourly"] == Decimal("0.0075") and rate["monthly"] == Decimal("5"))
    region = _read("regions/" + REGION)
    require(region["id"] == REGION and region["status"] == "ok" and region["label"] == "Sydney, AU")
    slots = _read("regions/" + REGION + "/availability")
    require([x for x in slots if x["plan"] == SIZE] ==
            [dict(region=REGION, plan=SIZE, available=True)])
    image = _read("images/" + IMAGE)
    require(image["id"] == IMAGE and image["status"] == "available" and image["deprecated"] is False)
    return 7500, 5000000


@dataclass(frozen=True)
class Terms:
    account: str
    gst_percent: int
    valid_until: int


class Pricing:
    """Only the installed independent billing authority may supply verified_terms."""
    def __init__(self, account, verified_terms):
        require(type(account) is str and re.fullmatch("[0-9a-f]{64}", account) and int(account, 16))
        self.account, self.authority = account, verified_terms
        self.first = None
        self.closed = False

    def quote(self, receipt):
        require(not self.closed)
        self.closed = True
        require(type(receipt) is bytes and len(receipt) < 4096)
        plan = json.loads(receipt, object_pairs_hook=_unique)
        fields = [plan[k] for k in ("source","bundle","attempt","saved_plan_sha256")]
        require(all(type(x) is str and re.fullmatch("[a-f0-9]{%d}" % size, x) and int(x, 16)
                    for x, size in zip(fields, (40, 64, 64, 64))))
        require(receipt == _public(*fields))
        hourly, monthly = catalogue()
        terms = self.authority.verified_terms(receipt)
        require(type(terms) is Terms and terms.account == self.account and
                type(terms.gst_percent) is int and terms.gst_percent in (0, 10)
                and type(terms.valid_until) is int and time.time() < terms.valid_until <= time.time()+1200)
        pair = receipt, terms
        require(self.first is None or self.first == pair)
        self.first = pair
        self.closed = False
        return dict(account=self.account, currency="USD", valid_until=terms.valid_until,
                    hourly=hourly, monthly_cap=monthly, one_time=0, one_time_tax=0,
                    hourly_tax=hourly*terms.gst_percent//100,
                    monthly_tax=monthly*terms.gst_percent//100)
