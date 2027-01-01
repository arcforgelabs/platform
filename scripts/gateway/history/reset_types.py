"""Canonical records for the dedicated gateway transition."""
import hashlib
import json
import re

REPO = "arcforgelabs/platform"
HOST = "prod-forge-gateway"


class Refused(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Refused(reason)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False) + "\n").encode("utf-8")


def decode(raw):
    try:
        obj = json.loads(raw)
        require(type(obj) is dict and canonical(obj) == raw, "noncanonical record")
        return obj
    except (ValueError, RecursionError, TypeError):
        raise Refused("invalid private record") from None


def exact(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()), "unexpected fields")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hex_id(value, size=40):
    require(type(value) is str and re.fullmatch("[0-9a-f]{%d}" % size, value), "invalid digest")
