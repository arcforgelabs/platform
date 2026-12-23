"""Synthetic service fixture. No real audit files, log endpoint or production key."""
from unittest.mock import patch
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from admin_observer import _events, policy
from admin_projection import Projection, QUALIFIED_VERSION
from admin_filter import Source, select, EXPECTED, HOSTS, ROUTES, digest


def check(fault):
    keys = [Ed25519PrivateKey.generate() for _ in range(4)]
    sk, ak, ok, ck = [k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for k in keys]
    bind = dict(cluster=str(uuid4()), approval=digest(1), attempt=digest(2), subject=digest(3),
                nonce=digest(4), fence=digest(5), retirement_pin=digest(6), node=1,
                version=QUALIFIED_VERSION, policy=digest(policy()), reserved=980)
    from receipt_identity import ReceiptIdentity
    signer=ReceiptIdentity("filter",bind["attempt"],bind["fence"],1050,lambda:True)
    observer=ReceiptIdentity("observer",bind["attempt"],bind["fence"],1050,lambda:True)
    context={k:v for k,v in bind.items() if k not in {"subject","policy","retirement_pin"}}
    bind["retirement_pin"]=digest(digest(6))
    plan=dict(end=1050,source_key=digest(signer.public.hex()),observer_key=digest(observer.public.hex()),
              attempt=bind["attempt"],fence=bind["fence"])
    context["approval"]=bind["approval"]=digest(plan)
    for identity in (signer,observer):
        identity.bind(context,bind["subject"],digest(6),plan)
    sk,ak=signer.public,observer.public
    pin = digest(bind)
    req = [str(uuid4()) for _ in range(3)]
    ids = [digest(x) for x in req]
    signs = []

    class Pipeline:
        withdrawn = 0
        def http(self):
            records = [dict(binding=pin, subject=bind["subject"], request=ids[i], operation=op,
                            response=response) for i,(op,response) in enumerate(EXPECTED.items())]
            if fault=="subject": records[2]["subject"]=digest(12)
            if fault=="status": records[2]["response"]=[403,None]
            if fault=="identity": records[2]["request"]=ids[1]
            return records

        def matched(self, host, through):
            assert through==1000 and not self.withdrawn
            rows = []
            if host==HOSTS[int(fault=="follower")]:
                for i,(path,verb) in enumerate(ROUTES):
                    for phase in ("request","response"):
                        row=dict(request=dict(id=req[i],path=path,operation=verb),type=phase,
                                 time=f"1970-01-01T00:16:3{i}Z",response={"private":"discard"})
                        assert select(dict(row,request={"id":str(uuid4())}),ids) is None
                        rows.append(select(row,ids))
                if fault=="missing": rows.pop()
                if fault=="reversed": rows.reverse()
                if fault=="same_second":
                    rows=rows[4:]+rows[2:4]+rows[:2]
                    for item in rows: item["at"]=990
                if fault=="raw": rows[1]["response"]="discard"
                if fault=="path": rows[2]["path"]="sys/health"
            return dict(binding=pin, host=host, since=980, until=1001, active=HOSTS[0],
                        leadership_unchanged=fault!="leader",source="openbao-audit",
                        continuous=fault!="gap",dropped=int(fault=="loss"), rows=rows)

        def withdraw_once(self):
            self.withdrawn+=1
            return fault!="cleanup"

        def restored(self,host):
            return dict(binding=pin,host=host,filter_absent=True,reader_denied=fault!="access",
                        original_logging_verified=fault!="logging")

    pipeline = Pipeline()
    def sign(raw):
        assert pipeline.withdrawn==1 and b"discard" not in raw
        signs.append(raw)
        return signer.sign(raw)
    src = Source(bind,deadline=1050,pipeline=pipeline,source_key=sk,sign=sign,current=lambda:True)
    p = Projection(bind, deadline=1050,source_key=sk,observer_key=ak,owner_key=ok,
                   supervisor_key=ck,collect=src.collect,sign=observer.sign,current=lambda:True)
    try:
        result = _events(p,ak,bind,[{"at":995}],lambda:None)
    except RuntimeError:
        assert fault and not signs
    else:
        assert not fault and len(signs)==5 and [x["id"] for x in result]==ids
    assert pipeline.withdrawn==1
    if not fault:
        assert signer._key is None
    signer.close()
    observer.close()
    try: src.collect({})
    except RuntimeError: assert pipeline.withdrawn==1
    else: raise AssertionError("replay")


if __name__=="__main__":
    with patch("receipt_identity.time",return_value=1001),patch("admin_projection.time",return_value=1000),patch("admin_filter.time",return_value=1001):
        for fault in ("","subject","status","identity","missing","reversed","raw","path",
                      "same_second","follower","leader","gap","loss","cleanup","access","logging"):
            check(fault)
    print("PASS signed source to observer, 15 refusals, single withdrawal and replay denial")
