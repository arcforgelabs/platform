"""One approved operation within the existing attended Staff setup ceremony.
No credential acquisition, credential storage, launcher or runtime privilege.
"""
from reset_receiver import ROLE, POLICY, role_spec
from reset_types import exact, canonical, digest, hex_id, require
import json

MOUNT_NAME = "jwt-gateway-history"
PREFIX = "auth/" + MOUNT_NAME + "/"
ROLE_PATH = PREFIX + "role/" + ROLE


def settings(pins, holder, binding, policy):
    require(policy.splitlines()[-1] == 'path "auth/token/revoke-self" { capabilities = ["update"] }'
            and all(s.startswith("#") or not s.strip() for s in policy.splitlines()[:-1]),
            "policy content")
    keys = [x["public_key"] for x in pins["public_keys"].values()]
    require(keys and all(type(k) is str and k for k in keys)
            and pins["bound_issuer"].startswith("https://"),"missing reviewed pins")
    conf=dict(bound_issuer=pins["bound_issuer"],jwt_supported_algs=["ES256"],
        jwt_validation_pubkeys=["-----BEGIN PUBLIC KEY-----\n"+k+"\n-----END PUBLIC KEY-----\n" for k in keys])
    return conf,role_spec(binding,holder),policy


def readback(admin, desired):
    config,role,policy=desired
    mount=admin.mounts()[MOUNT_NAME+"/"]
    require(mount["type"]=="jwt" and admin.roles(PREFIX)==[ROLE],"unexpected mount")
    require(admin.policy(POLICY).rstrip("\n")==policy.rstrip("\n"), "policy changed")
    live=admin.read(PREFIX+"config")
    require(live["bound_issuer"]==config["bound_issuer"] and live["jwt_supported_algs"]==["ES256"]
            and [x.strip() for x in live["jwt_validation_pubkeys"]]==
                [x.strip() for x in config["jwt_validation_pubkeys"]]
            and all(live[k]=="" for k in ("default_role","jwks_url","oidc_discovery_url"))
            and not live.get("jwks_pairs"), "verifier differs")
    actual=admin.read(ROLE_PATH)
    expected=dict(role,token_ttl=300,token_max_ttl=300,token_explicit_max_ttl=300)
    require(canonical({k:actual[k] for k in expected})==canonical(expected)
            and actual.get("bound_claims_type","string")=="string" and
            not actual.get("token_period") and not actual.get("verbose_oidc_logging")
            and not actual.get("groups_claim") and not actual.get("user_claim_json_pointer"),
            "role differs")
    require(mount==admin.mounts()[MOUNT_NAME+"/"],"mount changed")
    return verification(mount["accessor"], desired)


def verification(accessor, desired):
    require(type(accessor) is str and 0 < len(accessor) <= 128, "missing verifier identity")
    return dict(accessor=accessor, readback=digest(canonical([accessor,*desired])))


def confirm(receipt, desired, source, holder, address, provisioning):
    # Only an independent root-owned ceremony receipt can identify the mount.
    exact(receipt,"source holder accessor readback")
    exact(provisioning,"issuer bao_address role readback holder source")
    hex_id(source)
    expected=verification(receipt["accessor"], desired)
    subject=digest(canonical(holder))
    require(canonical(receipt)==canonical(dict(source=source,holder=subject,**expected)),
            "wrong ceremony receipt")
    config,role,_=desired
    require(canonical(provisioning)==canonical(dict(
        source=source,holder=subject,issuer=config["bound_issuer"],bao_address=address,
        role=role,readback=expected["readback"])), "setup evidence differs")
    return True


def create_once(admin,desired,ceremony):
    config,role,policy=desired
    require(ceremony.verified_source_and_subject(digest(canonical(desired))) is True
            and ceremony.locked() is True,"not admitted")
    mounts=admin.mounts()
    policies=admin.policies()
    require(type(mounts) is dict and type(policies) is list and mounts and policies
            and MOUNT_NAME+"/" not in mounts and POLICY not in policies,"must reconcile")
    require(ceremony.begin_once() is True,"already attempted")
    require(ceremony.locked() is True,"lost custody, reconcile only")
    admin.enable_jwt(MOUNT_NAME)
    require(ceremony.locked() is True,"lost custody")
    admin.write(PREFIX+"config",config)
    require(ceremony.locked() is True,"lost custody, reconcile only")
    admin.install_policy(POLICY,policy)
    require(ceremony.locked() is True,"lost custody")
    admin.write(ROLE_PATH,role)
    evidence=readback(admin,desired)
    require(ceremony.locked() is True and ceremony.record_configuration(dict(evidence)) is True,
            "unconfirmed readback")
    require(ceremony.locked() is True,"lost custody, reconcile only")
    return evidence["readback"]
