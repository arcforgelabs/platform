#!/usr/bin/env python3
"""Staff sign-in checks with synthetic ES256 tokens.

Called by test-local.sh after staff-setup.sh has run against its throwaway
OpenBao: python3 test-staff.py <work dir with staff.key>. BAO_ADDR,
BAO_CACERT and GATEWAY_TOKEN come from the environment. Loopback only.
"""
import base64
import importlib.machinery
import importlib.util
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import threading
import time

operator_host = runpy.run_path(str(Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/tests/fixtures/operator-host.py"))
TEAM_BOX = operator_host["roboforge_box"]()

WORK = Path(sys.argv[1])
ISSUER = json.loads((WORK / "staff-jwt.json").read_text())["bound_issuer"]
GATEWAY = os.environ["GATEWAY_TOKEN"]
passed = failed = 0


def b64(data: bytes) -> bytes:
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def jwt(sub, azp, groups=None, key="staff.key", **claims):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": "openbao", "sub": sub, "azp": azp, "iat": now, "exp": now + 300, **claims}
    if groups is not None:
        body["groups"] = groups
    msg = b".".join(b64(json.dumps(x).encode()) for x in ({"alg": "ES256", "typ": "JWT"}, body))
    der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(WORK / key)],
                         input=msg, capture_output=True, check=True).stdout
    # DER ECDSA signature to the fixed 64-byte form JWS uses.
    rlen = der[3]
    r = int.from_bytes(der[4:4 + rlen], "big")
    s = int.from_bytes(der[6 + rlen:6 + rlen + der[5 + rlen]], "big")
    return (msg + b"." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def bao(args, token="", payload=None):
    env = {**os.environ, "BAO_TOKEN": token}
    return subprocess.run(["bao", *args], input=json.dumps(payload).encode() if payload else None,
                          env=env, capture_output=True)


def login(role, token_jwt, mount="jwt-staff"):
    r = bao(["write", "-format=json", f"auth/{mount}/login", "-"], payload={"role": role, "jwt": token_jwt})
    return json.loads(r.stdout)["auth"]["client_token"] if r.returncode == 0 else None


def check(ok, what):
    global passed, failed
    if ok:
        passed += 1
        print(f"ok    {what}")
    else:
        failed += 1
        print(f"FAIL  {what}")


def denied(r):
    return r.returncode != 0 and b"permission denied" in r.stderr


staff = login("staff", jwt("person-1", "openbao-cli", ["staff-write"]))
check(staff is not None, "a person in staff-write signs in through openbao-cli")
check(bao(["kv", "put", "-mount=secret", "flow/test", "value=synthetic"], staff).returncode == 0,
      "staff: put a key under secret/")
check(denied(bao(["kv", "get", "-mount=secret", "flow/test"], staff)), "staff: cannot read a key back")
check(denied(bao(["kv", "put", "-mount=secret", "break-glass/x", "value=x"], staff)), "staff: cannot write the canary path")
check(denied(bao(["auth", "enable", "userpass"], staff)), "staff: cannot change sign-in")
info = json.loads(bao(["token", "lookup", "-format=json"], staff).stdout)["data"]
check(info["explicit_max_ttl"] == 900 and info["policies"] == ["default"]
      and info.get("identity_policies") == ["staff-write"],
      "staff: 15-minute token with default and, through group staff-write, staff-write only")
for what, token_jwt in [
    ("no staff group", jwt("person-2", "openbao-cli", ["other"])),
    ("wrong client", jwt("person-1", "other-client", ["staff-write"])),
    ("wrong issuer", jwt("person-1", "openbao-cli", ["staff-write"], iss="https://wrong.example")),
    ("wrong audience", jwt("person-1", "openbao-cli", ["staff-write"], aud="other")),
    ("expired", jwt("person-1", "openbao-cli", ["staff-write"], exp=int(time.time()) - 60)),
    ("unpinned key", jwt("person-1", "openbao-cli", ["staff-write"], key="other.key")),
]:
    check(login("staff", token_jwt) is None, f"staff sign-in refused: {what}")

# A vendor parent key: staff put it, the gateway reads it only after approval.
check(bao(["kv", "put", "-mount=kv-admin", "cloudflare/master", "token=synthetic"], staff).returncode == 0,
      "staff: put a vendor parent key")
check(denied(bao(["read", "kv-admin/data/cloudflare/master"], staff)), "staff: cannot read a parent key")
held = bao(["read", "-format=json", "kv-admin/data/cloudflare/master"], GATEWAY)
wrap = json.loads(held.stdout).get("wrap_info", {}) if held.returncode == 0 else {}
check(bool(wrap.get("token")) and not json.loads(held.stdout).get("data"),
      "gateway: a parent key read waits for approval (no value yet)")
unwrap = ["write", "-format=json", "sys/wrapping/unwrap", "-"]
check(bao(unwrap, GATEWAY, {"token": wrap.get("token", "x")}).returncode != 0, "gateway: cannot unwrap before approval")
check(denied(bao(["write", "sys/control-group/authorize", f"accessor={wrap.get('accessor', 'x')}"], staff)),
      "staff-write alone cannot approve")
approver = login("staff", jwt("person-3", "openbao-cli", ["staff-approve"]))
check(approver is not None and bao(["write", "sys/control-group/authorize",
                                    f"accessor={wrap.get('accessor', 'x')}"], approver).returncode == 0,
      "a person in staff-approve approves the read")
got = bao(unwrap, GATEWAY, {"token": wrap.get("token", "x")})
check(got.returncode == 0 and json.loads(got.stdout)["data"]["data"]["token"] == "synthetic",
      "gateway: reads the parent key after approval")
check(denied(bao(["read", "kv-admin/data/cloudflare/master"], approver)), "staff-approve: cannot read a parent key")

# mint-token --master openbao: the real gateway sign-in, one
# approved read, then neither the wrapping token nor the job's token works.
loader = importlib.machinery.SourceFileLoader("mint_token", str(Path(__file__).parents[1] / "cloudflare/mint-token"))
mt = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(mt)
used, real_bao = {}, mt.bao


def spy(args, token, stdin=None):
    run = real_bao(args, token, stdin)
    if args[0] == "login":
        used["gateway"] = run.stdout.decode().strip()
    if args[0] == "read" and run.returncode == 0:
        used["wrap"] = json.loads(run.stdout).get("wrap_info", {}).get("token")
    return run


def mint_read(approve_with, wait=30):
    def show(accessor):
        seen = bao(["write", "-format=json", "sys/control-group/request", f"accessor={accessor}"], approver)
        used["path"] = json.loads(seen.stdout)["data"]["request_path"] if seen.returncode == 0 else None
        if approve_with:
            threading.Timer(1, bao, (["write", "sys/control-group/authorize", f"accessor={accessor}"],
                                     approve_with)).start()
    try:
        return mt.master_from_openbao(show=show, wait=wait, poll=0.5)
    except SystemExit:
        return None


mt.bao = spy
put = subprocess.run(["bao", "kv", "put", "-mount=kv-admin", "cloudflare/master", "token=-"], input=b"synthetic-master",
                     env={**os.environ, "BAO_TOKEN": staff}, capture_output=True)
check(put.returncode == 0, "staff: put the Cloudflare master from stdin, as put-parent.sh does")
check(mint_read(None, wait=2) is None, "mint-token: no approval, no value (stops at the time limit)")
check(mint_read(staff) is None, "mint-token: an approval by staff-write alone does not count")
check(mint_read(approver) == "synthetic-master", "mint-token: reads the master once after a staff-approve approval")
check(used.get("path") == "kv-admin/data/cloudflare/master", "staff-approve: sees which path waits, as staff-approve.sh shows")
check(used.get("wrap") and bao(["unwrap"], used["wrap"]).returncode != 0
      and bao(unwrap, GATEWAY, {"token": used.get("wrap", "x")}).returncode != 0,
      "mint-token: its wrapping token is dead after the read (no second unwrap by any token)")
check(bao(["token", "lookup"], used.get("gateway", "x")).returncode != 0, "mint-token: its gateway token is revoked")
# Exercise plain default entry (no show callback), its real accessor file and an
# outside approval against this loopback server. No device-client mock grants it.
from concurrent.futures import ThreadPoolExecutor
old_accessors = mt.ACCESSOR_DIR
mt.ACCESSOR_DIR = str(WORK / "mint-accessors")
Path(mt.ACCESSOR_DIR).mkdir(exist_ok=True)
try:
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(mt.master_from_openbao, wait=10, poll=0.1)
        accessor_file = Path(mt.ACCESSOR_DIR) / (str(os.getpid()) + ".accessor")
        deadline = time.monotonic() + 5
        # The producer creates the file before writing its accessor. Existence
        # alone can race with that write and submit an empty approval request.
        accessor = ""
        while time.monotonic() < deadline:
            try:
                accessor = accessor_file.read_text().strip()
            except FileNotFoundError:
                accessor = ""
            if accessor or future.done():
                break
            time.sleep(0.05)
        approved = (bao(["write", "sys/control-group/authorize", "accessor=" + accessor], approver)
                    if accessor else None)
        try:
            value = future.result(timeout=15)
        except SystemExit:
            # Report the real failed read rather than ending the whole staff
            # suite without its assertion and final failure count.
            value = None
        check(approved is not None and approved.returncode == 0
              and value == "synthetic-master" and not accessor_file.exists(),
              "plain default mint exposes its accessor, waits for outside approval, reads once and cleans up")
finally:
    mt.ACCESSOR_DIR = old_accessors

# Same-job human authorization is a distinct lifecycle boundary from attended approval.
original_login = mt.job_staff_login
job_approver = login("mint-parent", jwt("person-3", "openbao-mint", ["staff-approve", "staff-write"], aud="openbao-mint"), "jwt-mint")
mt.job_staff_login = lambda expected: job_approver
try:
    check(mt.master_from_openbao(wait=3, poll=0.1, job_approval=True) == "synthetic-master",
          "mint-token: job-owned device approval authorizes only its exact read")
    check(bao(["token", "lookup"], job_approver).returncode != 0,
          "mint-token: job-owned staff token is revoked after the one read")
finally:
    mt.job_staff_login = original_login
mt.bao = real_bao

# mint-token mint --openbao-path: the gateway writes a new
# key once with cas=0, a second write to the same path is refused, and the
# job's gateway token is revoked after the write.
mt.bao = spy
mt.put_openbao("keycloak-customer/r2-backup", {"r2_access_key_id": "synthetic-id"})
got = bao(["kv", "get", "-format=json", "-mount=secret", "keycloak-customer/r2-backup"], GATEWAY)
check(got.returncode == 0 and json.loads(got.stdout)["data"]["data"] == {"r2_access_key_id": "synthetic-id"},
      "mint-token: puts a new key at secret/keycloak-customer/r2-backup")
check(bao(["token", "lookup"], used.get("gateway", "x")).returncode != 0, "mint-token: its write token is revoked")
try:
    mt.put_openbao("keycloak-customer/r2-backup", {"r2_access_key_id": "other"})
    again = True
except SystemExit:
    again = False
got = bao(["kv", "get", "-format=json", "-mount=secret", "keycloak-customer/r2-backup"], GATEWAY)
check(not again and json.loads(got.stdout)["data"]["data"] == {"r2_access_key_id": "synthetic-id"},
      "mint-token: refuses to write over a key that is there (cas=0)")
mt.bao = real_bao

# linode-mint-token: the Linode parent from
# kv-admin/linode/parent, read through the Cloudflare mint's approved read.
put = subprocess.run(["bao", "kv", "put", "-mount=kv-admin", "linode/parent", "token=-"], input=b"synthetic-linode",
                     env={**os.environ, "BAO_TOKEN": staff}, capture_output=True)
check(put.returncode == 0, "staff: put the Linode parent from stdin, as put-parent.sh does")
lloader = importlib.machinery.SourceFileLoader("linode_mint", str(Path(__file__).parents[1] / "linode/mint-token"))
lm = importlib.util.module_from_spec(importlib.util.spec_from_loader(lloader.name, lloader))
lloader.exec_module(lm)


def linode_read(approve_with, wait=30):
    def show(accessor):
        if approve_with:
            threading.Timer(1, bao, (["write", "sys/control-group/authorize", f"accessor={accessor}"],
                                     approve_with)).start()
    try:
        return lm.parent_from_openbao(show=show, wait=wait, poll=0.5)
    except SystemExit:
        return None


check(linode_read(None, wait=2) is None, "linode-mint-token: no approval, no parent")
check(linode_read(approver) == "synthetic-linode", "linode-mint-token: reads the Linode parent once after a staff-approve approval")

# Dedicated device-client/mount identity must not inherit general staff grants,
# even for the same person who belongs to both staff groups.
mint_approver = login("mint-parent", jwt("person-3", "openbao-mint", ["staff-approve", "staff-write"], aud="openbao-mint"), "jwt-mint")
check(mint_approver is not None, "dedicated mint client signs into its separate mount")
for label, args in [
    ("general secret write", ["write", "secret/data/flow/nope", "-"]),
    ("handoff secret read", ["read", "secret/data/handoff/claude-link"]),
    ("direct parent read", ["read", "kv-admin/data/cloudflare/master"]),
    ("auth administration", ["write", "auth/jwt-mint/role/other", "role_type=jwt"]),
]:
    payload = {"data": {"value": "synthetic"}} if label == "general secret write" else None
    check(denied(bao(args, mint_approver, payload)), "mint identity refuses " + label)
check(login("mint-parent", jwt("person-3", "openbao-cli", ["staff-approve"]), "jwt-mint") is None,
      "general staff JWT cannot enter the mint role")
check(login("staff", jwt("person-3", "openbao-mint", ["staff-approve"], aud="openbao-mint")) is None,
      "mint JWT cannot enter the general staff role")
bao(["kv", "put", "-mount=kv-admin", "other/parent", "token=synthetic-other"], staff)
for path, admitted in [("kv-admin/data/cloudflare/master", True), ("kv-admin/data/linode/parent", True), ("kv-admin/data/other/parent", False)]:
    pending = json.loads(bao(["read", "-format=json", path], GATEWAY).stdout)["wrap_info"]
    authorized = bao(["write", "sys/control-group/authorize", "accessor=" + pending["accessor"]], mint_approver)
    status = bao(["write", "-format=json", "sys/control-group/request", "accessor=" + pending["accessor"]], mint_approver)
    approved = json.loads(status.stdout)["data"]["approved"] if status.returncode == 0 else None
    unwrapped = bao(["unwrap", "-format=json"], pending["token"])
    # OpenBao can acknowledge an ineligible authorize POST without satisfying
    # its identity factor. Prove the guarded-read effect, not that receipt.
    check(approved is admitted and (unwrapped.returncode == 0) == admitted,
          "mint identity parent authorization scope: " + path)
    bao(["token", "revoke", "-self"], pending["token"])
check(bao(["token", "revoke", "-self"], mint_approver).returncode == 0,
      "restricted mint token can revoke itself without the default policy")

# staff-approve.sh batch: one staff sign-in approves a listed
# batch of waiting reads, refuses the whole batch on one bad entry, and
# revokes its token. A python3 shim stands in for the YubiKey sign-in only.
shim = WORK / "shim"
shim.mkdir(exist_ok=True)
(shim / "python3").write_text(f"""#!/bin/sh
case "$1" in */staff-login.py) exit 0 ;; esac
exec {sys.executable} "$@"
""")
(shim / "python3").chmod(0o700)
approve_sh = str(Path(__file__).with_name("staff-approve.sh"))


def waiting(path):
    wrap = json.loads(bao(["read", "-format=json", path], GATEWAY).stdout)["wrap_info"]
    return wrap["accessor"], wrap["token"]


def approve_batch(args, answers):
    token = login("staff", jwt("person-3", "openbao-cli", ["staff-approve"]))
    env = {**os.environ, "BAO_TOKEN": token, "PATH": f"{shim}:{os.environ['PATH']}"}
    run = subprocess.run([approve_sh, *args], input=answers.encode(), env=env, capture_output=True)
    return run, token


def unwraps(wrap):
    return bao(["unwrap", "-format=json"], wrap).returncode == 0


(cf_acc, cf_wrap), (li_acc, li_wrap) = waiting("kv-admin/data/cloudflare/master"), waiting("kv-admin/data/linode/parent")
run, token = approve_batch([cf_acc, li_acc], "yes\n")
check(run.returncode == 0 and b"Approved 2 of 2" in run.stdout and unwraps(cf_wrap) and unwraps(li_wrap),
      "staff-approve.sh: one sign-in approves a batch of two reads (Cloudflare and Linode)")
check(b"1. kv-admin/data/cloudflare/master" in run.stdout and b"2. kv-admin/data/linode/parent" in run.stdout,
      "staff-approve.sh: shows the path of each read before the yes")
check(bao(["token", "lookup"], token).returncode != 0, "staff-approve.sh: its staff token is revoked at the end")
(a_acc, a_wrap), (b_acc, b_wrap) = waiting("kv-admin/data/cloudflare/master"), waiting("kv-admin/data/linode/parent")
run, _ = approve_batch(["--count", "2"], f"{a_acc}\n{b_acc}\nyes\n")
check(run.returncode == 0 and unwraps(a_wrap) and unwraps(b_wrap),
      "staff-approve.sh --count: signs in first, then takes the accessors, then approves")
expect = WORK / "expect"
expect.write_text("kv-admin/data/linode/parent\nkv-admin/data/cloudflare/master\n")
(e_acc, e_wrap), (f_acc, f_wrap) = waiting("kv-admin/data/cloudflare/master"), waiting("kv-admin/data/linode/parent")
run, _ = approve_batch(["--expect", str(expect), e_acc, f_acc], "")
check(run.returncode == 0 and unwraps(e_wrap) and unwraps(f_wrap) and b"Approved by the order" in run.stdout,
      "staff-approve.sh --expect: the order stands for the yes when the waiting reads match its record")
expect.write_text("kv-admin/data/linode/parent\n")
(g_acc, g_wrap), (h_acc, _) = waiting("kv-admin/data/cloudflare/master"), waiting("kv-admin/data/linode/parent")
run, _ = approve_batch(["--expect", str(expect), g_acc, h_acc], "yes\n")
check(run.returncode != 0 and not unwraps(g_wrap),
      "staff-approve.sh --expect: a read that is not on the record approves nothing, even with a yes")
old_acc, _ = waiting("kv-admin/data/cloudflare/master")
check(bao(["write", "sys/control-group/authorize", "accessor=" + old_acc], approver).returncode == 0,
      "the batch guard fixture has an approved request that has not been read")
fresh_acc, fresh_wrap = waiting("kv-admin/data/cloudflare/master")
run, _ = approve_batch([old_acc, fresh_acc], "yes\n")
check(run.returncode != 0 and b"approved already" in run.stderr and not unwraps(fresh_wrap),
      "staff-approve.sh: one read approved already, so no read in the batch is approved")
run, _ = approve_batch([fresh_acc, fresh_acc], "yes\n")
check(run.returncode != 0 and not unwraps(fresh_wrap), "staff-approve.sh: an accessor listed twice, so nothing is approved")
run, _ = approve_batch([fresh_acc], "no\n")
check(run.returncode != 0 and not unwraps(fresh_wrap), "staff-approve.sh: no typed yes, no approval")
run, _ = approve_batch([str(i) * 8 for i in range(1, 10)], "")
check(run.returncode == 2, "staff-approve.sh: refuses a batch of more than 8 reads")

# The retired transfer must stay closed even when older setup code runs.
for label, identity in (("gateway", GATEWAY), ("staff-write", staff), ("staff-approve", approver)):
    check(denied(bao(["write", "secret/data/handoff/claude-link", "-"], identity, {"data": {"value": "synthetic"}})),
          f"{label}: cannot write the retired hand-off")
    check(denied(bao(["read", "secret/data/handoff/claude-link"], identity)),
          f"{label}: cannot read the retired hand-off")
retired = "secret/metadata/handoff/claude-link"
check(bao(["delete", retired], GATEWAY).returncode == 0, "gateway: legacy metadata cleanup available")
absent = bao(["read", "-format=json", retired], GATEWAY)
check(absent.returncode == 2 and (absent.stdout + absent.stderr).strip() == f"No value found at {retired}".encode(),
      "gateway: legacy metadata absence is explicit")
check(denied(bao(["read", "secret/data/flow/test"], approver)), "staff-approve: cannot read another key")
check(denied(bao(["read", "secret/data/handoff/other"], approver)), "staff-approve: cannot read another hand-off")

# #848: authenticate a real source-configured Aegis certificate, not a
# synthetic policy-only token. Missing enrollment is the baseline regression.
def aegis_machine():
    machine = "prod-arc-maint-01"
    issued = bao(["write", "-format=json", f"pki-machines/issue/{machine}", f"common_name={machine}"], GATEWAY)
    check(issued.returncode == 0, "Aegis: gateway can enroll its separate machine certificate")
    if issued.returncode:
        return
    pem = WORK / "aegis.pem"
    pem.write_text("\n".join(json.loads(issued.stdout)["data"][k] for k in ("certificate", "private_key")))
    pem.chmod(0o600)

    def cert_login(path, name):
        return bao(["login", "-method=cert", "-token-only", f"-client-cert={path}", f"-client-key={path}", f"name={name}"])

    signed_in = cert_login(pem, machine)
    check(signed_in.returncode == 0, "Aegis: signs in with its own certificate")
    if signed_in.returncode:
        return
    token = signed_in.stdout.decode().strip()
    info = json.loads(bao(["token", "lookup", "-format=json"], token).stdout)["data"]
    check(info["policies"] == ["aegis-machine"] and not info.get("identity_policies"),
          "Aegis: only its own policy, no default, arc-read or staff grants")
    renewed = bao(["write", "-format=json", f"pki-machines/issue/{machine}", f"common_name={machine}"], token)
    check(renewed.returncode == 0, "Aegis: renew its own certificate")
    if renewed.returncode == 0:
        pair = json.loads(renewed.stdout)["data"]
        renewed_pem = WORK / "aegis-renewed.pem"
        renewed_pem.write_text(pair["certificate"] + "\n" + pair["private_key"])
        renewed_pem.chmod(0o600)
        fresh = cert_login(renewed_pem, machine)
        check(fresh.returncode == 0, "Aegis: renewed certificate can sign in")
        if fresh.returncode == 0:
            bao(["token", "revoke", "-self"], fresh.stdout.decode().strip())
    wrong_name = bao(["write", f"pki-machines/issue/{machine}", "common_name=prod-arc-haven"], token)
    check(wrong_name.returncode != 0 and b"not allowed" in wrong_name.stderr,
          "Aegis: its issuer refuses Haven's common name")
    check(cert_login(pem, "prod-arc-haven").returncode != 0,
          "Aegis: its certificate cannot select Haven's cert auth role")
    haven = bao(["write", "-format=json", "pki-machines/issue/prod-arc-haven", "common_name=prod-arc-haven"], GATEWAY)
    haven_pem = WORK / "haven.pem"
    haven_pair = json.loads(haven.stdout)["data"]
    haven_pem.write_text(haven_pair["certificate"] + "\n" + haven_pair["private_key"])
    haven_pem.chmod(0o600)
    check(cert_login(haven_pem, machine).returncode != 0,
          "Aegis: Haven's certificate cannot select Aegis's cert auth role")
    for args in [
        ["read", "secret/data/arc/a2a"],
        ["list", "secret/metadata/arc"],
        ["read", "kv-admin/data/cloudflare/master"],
        ["read", "kv-admin/data/linode/parent"],
        ["write", "secret/data/aegis/test", "value=x"],
        ["write", "cubbyhole/test", "value=x"],
        ["write", "pki-machines/issue/prod-arc-haven", "common_name=prod-arc-haven"],
        ["write", "pki-machines/roles/prod-arc-maint-01", "allow_any_name=true"],
        ["write", "pki-machines/root/generate/internal", "common_name=rogue"],
        ["write", "ssh-operators/sign/openclaw", "public_key=invalid"],
        ["write", "ssh-operators/config/ca", "generate_signing_key=true"],
        ["write", "auth/cert/certs/prod-arc-maint-01", "token_policies=arc-read"],
        ["write", "sys/policies/acl/aegis-machine", 'policy=path "*" { capabilities = ["sudo"] }'],
        ["auth", "enable", "userpass"],
    ]:
        check(denied(bao(args, token)), "Aegis denied: " + " ".join(args[:2]))
    # cert-auth token renewal remains bound to the authenticating certificate.
    token_renewal = subprocess.run(["bao", "token", "renew"], capture_output=True,
                                   env={**os.environ, "BAO_TOKEN": token,
                                        "BAO_CLIENT_CERT": str(pem), "BAO_CLIENT_KEY": str(pem)})
    check(token_renewal.returncode == 0, "Aegis: renew its own token with its bound certificate")
    check(bao(["token", "revoke", "-self"], token).returncode == 0, "Aegis: revoke its own token")


aegis_machine()

# The dedicated fixed-action role verifies real signed claims but gives no
# operation authority by itself. The installed sign-in helper additionally
# compares its verified metadata before creating the one-use exact wire.
def fixed_git_auth():
    holder = "11111111-2222-4333-8444-555555555555"
    other = "99999999-2222-4333-8444-555555555555"
    path = Path(__file__).with_name("staff-login.py")
    loader = importlib.machinery.SourceFileLoader("fixed_git_auth_staff", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    claims = dict(aud="openbao-git-repair", git_repair_holder=holder, git_repair_action=f"{TEAM_BOX}/git-repair")
    for subject in (holder, other):
        signed = jwt(subject, "openbao-git-repair", **claims)
        result = bao(["write", "-format=json", "auth/jwt-git-repair/login", "-"],
                     payload={"role": f"{TEAM_BOX}-git-repair", "jwt": signed})
        check(result.returncode == 0, "fixed Git: valid dedicated signed claims authenticate")
        if result.returncode:
            continue
        validated = json.loads(result.stdout)
        token = validated["auth"]["client_token"]
        try:
            receipt = module.git_repair_receipt(validated)
        except ValueError:
            check(subject == other, "fixed Git: a non-holder gets no action receipt")
        else:
            check(subject == holder and receipt["approval_id"] == validated["request_id"],
                  "fixed Git: receipt truthfully names private holder and actual login request")
        for args in (["read", "kv-admin/data/cloudflare/master"], ["read", "secret/data/arc/a2a"],
                     ["write", "ssh-operators/sign/openclaw", "public_key=invalid"]):
            check(denied(bao(args, token)), "fixed Git auth token has no secret, parent or SSH authority")
        check(bao(["token", "revoke", "-self"], token).returncode == 0, "fixed Git: self-revocation succeeds")
    for overrides in ({"aud": "openbao"}, {"azp": "openbao-cli"},
                      {"git_repair_action": "box.root"}, {"iss": "https://wrong.example"}):
        values = dict(claims, **overrides)
        azp = values.pop("azp", "openbao-git-repair")
        result = bao(["write", "-format=json", "auth/jwt-git-repair/login", "-"],
                     payload={"role": f"{TEAM_BOX}-git-repair", "jwt": jwt(holder, azp, **values)})
        check(result.returncode != 0, "fixed Git: wrong issuer/audience/client/action is refused")

fixed_git_auth()


def fixed_gateway_role_auth():
    holder = "11111111-2222-4333-8444-555555555555"
    other = "99999999-2222-4333-8444-555555555555"
    action = "prod-forge-gateway/role-run"
    client = "openbao-gateway-role"
    path = Path(__file__).with_name("staff-login.py")
    loader = importlib.machinery.SourceFileLoader("gateway_role_staff", str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    claims = dict(aud=client, gateway_role_holder=holder, gateway_role_action=action, auth_time=305)
    for subject in (holder, other):
        signed = jwt(subject, client, **claims)
        result = bao(["write", "-format=json", "auth/jwt-gateway-role/login", "-"],
                     payload={"role": "gateway-role", "jwt": signed})
        check(result.returncode == 0, "gateway role: the isolated role validates the dedicated signed claims")
        if result.returncode:
            continue
        validated = json.loads(result.stdout)
        token = validated["auth"]["client_token"]
        try:
            receipt = module.gateway_role_receipt(validated, signed, 300, 310)
        except ValueError:
            check(subject == other, "gateway role: a different staff subject has no approval receipt")
        else:
            check(subject == holder and receipt["approval_id"] == validated["request_id"],
                  "gateway role: receipt identifies the named holder and actual sign-in")
        for args in (["read", "kv-admin/data/cloudflare/master"], ["read", "secret/data/arc/a2a"],
                     ["write", "ssh-operators/sign/openclaw", "public_key=invalid"],
                     ["write", "sys/control-group/authorize", "accessor=synthetic"]):
            check(denied(bao(args, token)), "gateway role authentication has no other authority")
        check(bao(["token", "revoke", "-self"], token).returncode == 0, "gateway role: revoke the auth-only token")
    for overrides in ({"aud": "openbao"}, {"azp": "openbao-cli"},
                      {"gateway_role_action": "prod-forge-gateway/tools-run"}, {"iss": "https://wrong.example"}):
        values = dict(claims, **overrides)
        azp = values.pop("azp", client)
        result = bao(["write", "-format=json", "auth/jwt-gateway-role/login", "-"],
                     payload={"role": "gateway-role", "jwt": jwt(holder, azp, **values)})
        check(result.returncode != 0, "gateway role: wrong issuer, audience, client or action is refused")


fixed_gateway_role_auth()

print(f"{passed} passed, {failed} failed (staff sign-in)")
sys.exit(1 if failed else 0)
