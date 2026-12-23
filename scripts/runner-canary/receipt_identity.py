"""One temporary signing identity inside one independently supervised process.

No network interface or private-key serialization. A role-specific collector
must generate each record itself before invoking this internal function.
The external owner must verify process exit; close alone is not proof.
"""
import json
import os
from threading import Lock
from time import time, monotonic

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from admin_projection import SOURCE, PURPOSE, VOTERS, EXPECTED
from admin_observer import policy
from supervised_install import digest
from install_service import require
from reconcile_grant import _hash
from supervised_install import canonical

ISSUE=b"admin-self-retirement"
CHECK=b"admin-independent-retirement"
DENY=b"admin-inventory-denial"
ADMIT=b"admin-inventory-admitted"
RETIRE=b"admin-inventory-retired"
ROLES={"owner":{ISSUE},"observer":{PURPOSE,CHECK,DENY},
       "cleanup":{ADMIT,RETIRE},"filter":{SOURCE}}


class ReceiptIdentity:
    def __init__(self, role, attempt, fence, end, current):
        _hash(attempt)
        _hash(fence)
        now=time()
        require(role in ROLES and type(end) is int and now < end <= now+300
                and current() is True)
        self._pid=os.getpid()
        self._role=role
        self._attempt,self._fence=attempt,fence
        self._end=end
        self._stop=monotonic()+end-now
        self._current=current
        self._lock=Lock()
        self._key=Ed25519PrivateKey.generate()
        self.public=self._key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
        self._seen=set()
        self._approval=None
        self._collection=None

    def _alive(self):
        require(self._pid==os.getpid() and self._key is not None and
                self._current() is True and time()<self._end and monotonic()<self._stop)

    def close(self):
        with self._lock:
            self._key=None

    def _schema(self, purpose, row):
        if purpose in (RETIRE,DENY):
            expected=dict(approval=self._approval,context=self._context,nonce=self._retirement,
                          policy=digest(policy()),reader_revoked=True,policy_removed=True,
                          no_reissue=True,projection_closed=True)
            if purpose==DENY:
                expected.update(list_denied=True,lookup_denied=True,unrelated_intact=True)
        else:
            expected=dict(self._binding,subject=self._subject)
            if purpose in (ADMIT,SOURCE,PURPOSE):
                expected.update(policy=digest(policy()),retirement_pin=digest(self._retirement))
            if purpose==ADMIT:
                expected.update(active_node=1,single_use=True,independent_cutoff=True,
                                exclusive=True,orphan=True,default_policy=False,no_inheritance=True,exact_grant=True,matching_events_only=True)
            else:
                events=row["events"]
                require(type(events) is list and len(events)<=3)
                for event in events:
                    _hash(event["id"])
                    op=event["operation"]
                    require(op in EXPECTED and type(event["at"]) is int and
                            canonical(event)==canonical(dict(operation=op,at=event["at"],id=event["id"],
                                                              subject=self._subject,response=EXPECTED[op])))
                expected.update(events=events)
                if purpose in (SOURCE,PURPOSE):
                    require(type(row["through"]) is int and self._binding["reserved"]<=row["through"]<=time())
                    expected.update(voter=row["voter"],since=self._binding["reserved"],
                                    through=row["through"],complete=True,no_gaps=True)
                    if purpose==SOURCE:
                        expected.update(collection=row["collection"],correlated=True)
                else:
                    require([r["operation"] for r in events]==list(EXPECTED))
                    if purpose==CHECK:
                        views=row["inventories"]
                        require(type(views) is list and len(views)==3)
                        for n,view in enumerate(views):
                            _hash(view["id"])
                            _hash(view["unrelated"])
                            require(type(view["at"]) is int and type(view["other_count"]) is int and
                                    canonical(view)==canonical(dict(id=view["id"],at=view["at"],
                                    roots=[] if n else [self._subject],unrelated=view["unrelated"],
                                    other_count=view["other_count"],complete=True)))
                        expected.update(inventories=views,continuous_lock=True,leader_unchanged=True,
                                        audit_complete=True,single_issuance=True,no_other_revocations=True,
                                        no_outstanding_admin=True,admission_paused=True,rollback_armed=True)
        require(canonical(row)==canonical(expected))

    def sign(self, message):
        with self._lock:
            try:
                self._alive()
                require(type(message) is bytes and len(message)<=16500)
                header,raw=message.split(b"\0",1)
                purpose=header.removeprefix(b"writer-2059/")
                require(header==b"writer-2059/"+purpose and purpose in ROLES[self._role])
                row=json.loads(raw)
                require(type(row) is dict and 0<len(raw)<=16384 and canonical(row)==raw)
                approval=row["approval"]
                _hash(approval)
                require(approval==self._approval)
                if purpose in (RETIRE,DENY):
                    require(row["context"]==self._context and row["nonce"]==self._retirement)
                else:
                    require(row["attempt"]==self._attempt and row["fence"]==self._fence
                            and row["nonce"]==self._nonce)
                self._schema(purpose,row)
                voter=None
                if purpose in (SOURCE,PURPOSE):
                    voter=row["voter"]
                    require(type(voter) is int and voter in VOTERS and
                            row["subject"]==self._subject and row["complete"] is True and row["no_gaps"] is True)
                    if purpose==SOURCE:
                        _hash(row["collection"])
                        if self._collection is None:
                            self._collection=row["collection"]
                        require(row["collection"]==self._collection)
                if purpose==CHECK:
                    require(all((PURPOSE,v) in self._seen for v in VOTERS))
                require((purpose,voter) not in self._seen)
                self._seen.add((purpose,voter))
                signature=self._key.sign(message)
                self._alive()
                if purpose in (ISSUE,DENY,RETIRE) or (purpose==SOURCE and len(self._seen)==5):
                    self._key=None
                return signature
            except BaseException:
                self._key=None
                raise

    def bind(self, context, subject, retirement_nonce, plan):
        """After the independent approver pins all four public keys and the attempt."""
        from admin_projection import _validate
        with self._lock:
            try:
                self._alive()
                require(self._approval is None and context["attempt"]==self._attempt
                        and context["fence"]==self._fence)
                for value in (context["approval"],context["nonce"],subject,retirement_nonce):
                    _hash(value)
                _validate(dict(context,subject=subject,policy=digest(policy()),retirement_pin=digest(retirement_nonce)))
                field={"filter":"source_key","owner":"owner_key","cleanup":"supervisor_key","observer":"observer_key"}[self._role]
                require(context["approval"]==digest(plan) and plan[field]==digest(self.public.hex())
                        and plan["end"]==self._end and plan["attempt"]==self._attempt
                        and plan["fence"]==self._fence)
                self._binding=dict(context)
                self._context=digest(context)
                self._subject=subject
                self._retirement=retirement_nonce
                self._nonce=context["nonce"]
                self._approval=context["approval"]
            except BaseException:
                self._key=None
                raise
