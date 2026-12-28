"""Prepare only the public part of an independently approved #2847 withdrawal.

No SSH, credential, session, kit, or OpenBao writes. The caller must authenticate
the original installation record and fresh owner review independently.
"""
import re
import time
from private2847 import Packet, digest, require


def prepare(*, original, installation, receipt, cluster_id, group_id, group,
            accessor, uuid, source, node, review, start, end):
    require(type(original) is dict and set(original) == {
        "issue", "action", "source", "start", "end", "cluster", "node",
        "group_record", "review", "pins", "package"})
    require(original["issue"] == 2847 and original["action"] == "install")
    require(type(installation) is str and installation == digest(original))
    require(type(receipt) is list and len(receipt) == 2 and receipt[0] == installation)
    require(all(type(x) is str and x.strip() == x and x for x in
                (cluster_id, group_id, group, accessor, uuid, source, review)))
    require(re.fullmatch("[a-f0-9]{40}", source))
    require(re.fullmatch("[a-f0-9]{64}", review) and review != original["review"])
    require(type(node) is int and 1 <= node <= 5)
    require(type(start) is type(end) is int and start <= time.time() < end <= start + 300)
    require(type(original["start"]) is int and start >= original["start"])
    require(original["cluster"] == digest(cluster_id))
    require(original["group_record"] == digest([group_id, group]))
    identity = digest([accessor, uuid])
    require(identity == receipt[1])
    order = dict(issue=2847, action="withdraw", source=source, node=node,
                 start=start, end=end, cluster=original["cluster"],
                 group_record=original["group_record"], review=review,
                 installation=installation, identity=identity)
    return Packet(order, None)
