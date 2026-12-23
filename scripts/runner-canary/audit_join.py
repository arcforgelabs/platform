"""Inside the filter only. Never emit addresses, accessors or raw requests.

The collector must independently prove a direct, dedicated, single-request
connection to the pinned leader with no proxy, address translation or reuse.
A matching socket alone is insufficient to establish the caller or outcome.
"""
from admin_filter import ROUTES, select, digest, require


def correlate(rows, leases):
    require(type(leases) is tuple and len(leases)==3 and len(set(leases))==3)
    for ip,port in leases:
        require(type(ip) is str and bool(ip) and type(port) is int and 0<port<=65535)
    matched=[[],[],[]]
    ids=[None]*3
    for row in rows:
        req=row["request"]
        peer=(req.get("remote_address"),req.get("remote_port"))
        if peer not in leases:
            continue
        i=leases.index(peer)
        require(type(peer[1]) is int and (req["path"],req["operation"])==ROUTES[i])
        ident=digest(req["id"])
        if ids[i] is None:
            require(ident not in ids)
            ids[i]=ident
        require(i==sum(map(len,matched))//2)
        require(ident==ids[i] and len(matched[i])<2)
        projected=select(row,ids)
        require(projected["phase"]==("request","response")[len(matched[i])])
        matched[i].append(projected)
    require(all(len(pair)==2 for pair in matched))
    return tuple(ids), tuple(item for pair in matched for item in pair)
