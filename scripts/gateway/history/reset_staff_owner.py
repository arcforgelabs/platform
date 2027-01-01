"""Identity comparison inside the installed Staff owner. Never serialise the subject."""
from reset_types import canonical, digest, hex_id, require
from reset_install_receipt import corroborate_subject, Ceremony
from reset_provision import settings, create_once
from reset_history_admin import HistoryAdmin
from reset_receiver import UUID
import re, os, stat, subprocess, sys
from pathlib import Path
from contextlib import ExitStack

NAMES=("openid_client","openid_client_default_scopes","openid_client_optional_scopes",
       "openid_audience_protocol_mapper")
TARGETS=tuple("keycloak_"+name+".gateway_history[0]" for name in NAMES)+tuple(
    'keycloak_openid_hardcoded_claim_protocol_mapper.gateway_history["gateway_history_'+field+'"]'
    for field in ("holder","action"))


def verify_private_plan(plan):
    """Run only the trusted check entry point. No file or output from a caller."""
    # Use the reviewed embedded verifier from this same protected source tree.
    script=Path(__file__).resolve().parents[3] / "ansible/roles/gateway-runner/files/platform-tofu"
    marker=b"check_history_staff_plan() {\n"
    _, body = script.read_bytes().split(marker)
    code=body.split(b"3<<'PY'\n",1)[1].split(b"\nPY\n}",1)[0]+b"\n"
    require(digest(code)=="2d94be0af4a7fc82bf36c098873a7468f69860d25844b9828997246995cd6e39","unreviewed checker")
    data=canonical(plan)
    require(len(data)<=16*1024*1024,"oversized plan")
    verified=subprocess.run([sys.executable,"-I","-B","-c",code.decode("utf-8"),"check",
                             *("-target="+address for address in TARGETS)],
                            input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            close_fds=True,env={"LANG":"C.UTF-8"},timeout=15,check=False)
    require(verified.returncode==0 and verified.stdout==b"no-op\n","refresh not verified")
    return "no-op"


def read_identity(owner):
    """Require a fresh enabled plan and independently read a completed install under lock."""
    require(owner.locked() is True,"not admitted")
    source=owner.verified_installed_source()
    hex_id(source)
    journal=owner.installed_journal()
    require(re.fullmatch(r"shared-[1-9][0-9]*-install-01",journal),"unexpected journal")
    rows=owner.verified_direct_entries(journal)
    initial=canonical(rows)
    status,plan=owner.refresh_history(source,TARGETS)
    require(type(status) is int and status==0 and owner.locked() is True,"refresh refused")
    check=verify_private_plan(plan)
    holder=corroborate_subject(rows,journal,source,plan,check)
    require(UUID.fullmatch(holder) and owner.verified_installed_source()==source and
            owner.installed_journal()==journal and owner.locked() is True and
            canonical(owner.verified_direct_entries(journal))==initial,"installation changed")
    return holder


class SetupWindow:
    """The admitted owner refreshes in-process under these locks, without nested host_lock."""
    def __init__(self,owner,stack):
        self.owner=owner
        self.files=[]
        role=owner.role
        # Own target locks first. Do not call a wrapper that reacquires any of them.
        for name in ("openbao","staff-keycloak",role.TOOLS_LOCK,role.ROLE_LOCK):
            fd=role.host_lock(name,wait=0)
            stack.callback(os.close,fd)
            self.files.append((fd,os.path.join(role.LOCK_DIR,name+".lock")))
        self.source=owner.verified_installed_source()
        self.journal=owner.installed_journal()
        require(re.fullmatch(r"shared-[1-9][0-9]*-install-01",self.journal),"unexpected journal")
        self.entries=canonical(owner.verified_direct_entries(self.journal))
        require(self.locked(),"setup fence missing")

    def __getattr__(self,name):
        return getattr(self.owner,name)

    def locked(self):
        for fd,path in self.files:
            st=os.lstat(path)
            require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and
                    os.path.samestat(os.fstat(fd),st),"replaced lock")
            with open(f"/proc/self/fdinfo/{fd}",encoding="ascii") as info:
                require(any(row.startswith("lock:") and row.split()[2:5]==["FLOCK","ADVISORY","WRITE"]
                            for row in info),"lost lock")
        return (len(self.files)==4 and self.owner.locked() is True and
                self.owner.verified_installed_source()==self.source and
                self.owner.installed_journal()==self.journal and
                canonical(self.owner.verified_direct_entries(self.journal))==self.entries and
                self.owner.locked() is True)


def enroll(owner,transport):
    with ExitStack() as stack:
        window=SetupWindow(owner,stack)
        result=_enroll(window,transport)
        require(window.locked(),"lost setup window, reconcile only")
        return result


def _enroll(owner,transport):
    """One fixed auth-only enrollment. A publisher cannot supply the setup decision."""
    holder=read_identity(owner)
    subject=digest(canonical(holder))
    source=owner.verified_installed_source()
    approval=owner.approved_history_setup()
    hex_id(approval,64)
    desired=settings(owner.reviewed_issuer(),holder,approval,owner.reviewed_policy())
    require(owner.setup_authorized(source,subject,digest(canonical(desired))) is True
            and owner.independent_staff_subject()==holder and owner.locked() is True,
            "independent approval missing")
    ceremony=Ceremony(owner,desired)
    require(ceremony.source==source,"different installed source")
    admin=HistoryAdmin(transport,desired,ceremony.locked)
    return create_once(admin,desired,ceremony)
