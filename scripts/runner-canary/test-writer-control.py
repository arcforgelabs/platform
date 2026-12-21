"""Disposable stock OpenBao only. Reuse the delegated fixture and substitute test sessions."""
from pathlib import Path
import runpy
import sys
import time
import secrets
import jwt
from urllib.parse import urlencode
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import writer_control as control
import job_delegation as jobs
import pilot_owner as owner

suite = runpy.run_path(str(HERE / "test-job-delegation.py"))
original = jobs.install


def exercise(call, root, port):
    tokens = []

    def install(plan, approved, journal, request):
        proof, accessors, store = original(plan, approved, journal, request)
        saved = dict(store=store, accessors=accessors, keys=plan["keys"], cluster=plan["cluster"],
                     subject=plan["subject"], entity=plan["entity"], approval=approved, proof=proof)
        packet = dict(installation=saved, address="100.64.0.9", restore_address="100.64.0.10", source=plan["source"],
                      start=plan["start"], end=plan["end"], deploy=plan["deploy"])
        suite["refused"](lambda: control.install(packet, "0"*64, journal, request))
        shared = packet | {"restore_address":packet["address"]}
        suite["refused"](lambda: control.install(shared, jobs.digest(shared), journal, request))
        bad = packet | {"restore_address":"192.0.2.1"}
        suite["refused"](lambda: control.install(bad, jobs.digest(bad), journal, request))
        assert not (journal / "control-reserved").exists()
        for action in control.ACTIONS:
            owner.absent(request,control.ROLE+"-"+action)
            owner.absent(request,owner.ACL+control.NAME+"-"+action)
        control.install(packet, jobs.digest(packet), journal, request)
        for action,address in (("stop",packet["address"]),("restore",packet["restore_address"])):
            assert owner.read(request,control.ROLE+"-"+action)["token_bound_cidrs"] == [address]
        session = call("POST", owner.STAFF + "/oidc/auth_url", None, dict(role=control.NAME+"-stop",
            redirect_uri=owner.staff_role(plan["subject"])["allowed_redirect_uris"][0],
            client_nonce="a"*64))["data"]
        assert "max_age=1" in session["auth_url"]
        for action in ("restore","stop","restore","observe"):
            tokens.append(call("POST", "auth/token/create-orphan", root, dict(policies=[control.NAME+"-"+action if action!="observe" else jobs.PREFIX+"inspector"],
                ttl=180 if len(tokens)!=1 else 60, num_uses=2 if len(tokens) in (1,2) else 0, renewable=False, no_default_policy=True))["auth"]["client_token"])
        return proof, accessors, store

    def after(api, private, keys, proof, approval, journal, plan, accessors):
        call("GET", "auth/token/lookup-self", root, None, 403)
        test, stop, restore, observe = tokens
        for method, path in (("GET",jobs.BASE+"create/test"),("POST","auth/token/create"),
                             ("DELETE",owner.ACL+owner.APPROVER_POLICY),("POST",control.ROLE),
                             ("POST","sys/control-group/authorize")):
            call(method,path,test,{},403)
        def github():
            role=jobs.role("github")
            claims=dict(iss=jobs.DISCOVERY,sub=role["bound_subject"],aud=role["bound_audiences"][0],
                        exp=int(time.time())+20,iat=int(time.time()),jti=secrets.token_hex(16),
                        **role["bound_claims"],run_id="10001",sha="a"*40,workflow_sha="a"*40)
            signed=jwt.encode(claims,private["github"],algorithm="RS256")
            return jobs.session("github",call("POST",jobs.mount("github")+"/login",None,dict(role="job",jwt=signed)))
        path=jobs.paths("10001","a"*40)[1]
        old=github()
        assert api(old)("GET",path,None)[0]==404
        for action,key in (("stop",stop),("restore",restore)):
            step=journal/action
            step.mkdir()
            if action=="restore":
                payload=dict(cas=0,policy=jobs.rules(accessors)[control.TARGET])
                for bad in (dict(policy="different",cas=0),payload|{"cas":1},payload|{"extra":True},
                            dict(policy=payload["policy"])):
                    call("POST",control.TARGET,test,bad,403)
            now=int(time.time())
            event=dict(action=action, accessors=accessors,cluster=plan["cluster"],entity=plan["entity"],
                       deploy=plan["deploy"],source=plan["source"],start=now-1,end=now+55,
                       evidence="f"*64,nonce=secrets.token_hex(32),node=1,installation=proof,paused_at=now-500)
            if action=="restore":
                late=event|{"paused_at":now}
                suite["refused"](lambda: control.validate_event(late,jobs.digest(late)))
            if action=="restore":
                assert api(old)("GET",path,None)[0]==403
                time.sleep(62)
                event.update(start=int(time.time())-1,end=int(time.time())+55)
            name=control.NAME+"-"+action
            def mock(node,method,target,token,body):
                if target.endswith("/auth_url"):
                    assert body["role"]==name
                    query=urlencode(dict(client_id=owner.CLIENT,redirect_uri=body["redirect_uri"],
                                         state="fixture",max_age=1,response_type="code"))
                    url=control.STAFF_ISSUER+"/protocol/openid-connect/auth?"+query
                    return 200,dict(data=dict(auth_url=url,state="fixture",poll_interval=1))
                if target.endswith("/poll"):
                    return 200,dict(auth=dict(entity_id=plan["entity"],policies=[name],token_policies=[name],
                                    token_type="service",client_token=key,lease_duration=55))
                return api(token)(method,target,body)
            def attended():
                control.attended(event,jobs.digest(event),step,api(observe),lambda *_:None,lambda _:event["evidence"])
            with patch.object(control,"api",mock):
                attended()
                suite["refused"](attended)
            call("POST","auth/token/revoke-self",key,{},403)
        call("POST","auth/token/revoke-self",test,{},204)
        assert api(old)("GET",path,None)[0]==403
        assert api(github())("GET",path,None)[0]==404
        print("Direct control stopped and restored the reviewed policy after admin removal.")

    def checked(*args):
        after(*args)
        suite["test_jobs"](*args)

    with patch.object(jobs,"install",install), patch.dict(suite["exercise"].__globals__,{"test_jobs":checked}):
        suite["exercise"](call,root,port)


if __name__ == "__main__":
    suite["fixtures"]["fixture"](sys.argv[1],checks=exercise,with_port=True)
