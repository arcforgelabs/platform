"""Limited interface to the attended setup transport. No credential handling."""
from reset_provision import MOUNT_NAME, ROLE_PATH, PREFIX, POLICY
from reset_types import canonical, require


class HistoryAdmin:
    def __init__(self,transport,desired,locked):
        self._transport=transport
        self._locked=locked
        self._writes=[
            ("sys/auth/"+MOUNT_NAME,canonical({"type":"jwt"})),
            (PREFIX+"config",canonical(desired[0])),
            ("sys/policies/acl/"+POLICY,canonical({"policy":desired[2]})),
            (ROLE_PATH,canonical(desired[1]))]
        self._stopped=False

    def _request(self,method,path,value=None):
        require(not self._stopped and self._locked() is True,"setup stopped")
        self._stopped=True
        if method=="POST":
            require(self._writes and self._writes[0]==(path,canonical(value)),"unapproved setting")
            self._writes.pop(0)
        else:
            require((method,path) in {
                ("GET","sys/auth"),("LIST","sys/policies/acl"),
                ("GET","sys/policies/acl/"+POLICY),("LIST",PREFIX+"role"),
                ("GET",PREFIX+"config"),("GET",ROLE_PATH)} and value is None,"unexpected read")
        result=self._transport(method,path,value)
        require(self._locked() is True,"lost custody")
        if method=="POST":
            require(result is True,"write uncertain")
        else:
            require(type(result) is dict and type(result.get("data")) is dict and
                    result["data"] and not result.get("errors"),"read failed")
            result=result["data"]
            if method=="LIST":
                keys=result.get("keys")
                require(type(keys) is list and keys and
                        all(type(k) is str and k.strip()==k and k and k.isprintable() for k in keys)
                        and len(set(keys))==len(keys),"invalid list")
            elif path=="sys/auth":
                require(all(type(k) is str and k.endswith("/") and type(v) is dict and
                            type(v.get("type")) is str and v["type"] for k,v in result.items()),
                        "invalid mounts")
            elif path=="sys/policies/acl/"+POLICY:
                require(type(result.get("policy")) is str and result["policy"],"invalid policy")
        self._stopped=False
        return result

    def mounts(self):
        return self._request("GET","sys/auth")

    def policies(self):
        return self._request("LIST","sys/policies/acl")["keys"]

    def roles(self,prefix):
        require(prefix==PREFIX,"wrong mount")
        return self._request("LIST",PREFIX+"role")["keys"]

    def policy(self,name):
        require(name==POLICY,"wrong policy")
        return self._request("GET","sys/policies/acl/"+POLICY)["policy"]

    def read(self,path):
        require(path in (PREFIX+"config",ROLE_PATH),"wrong resource")
        return self._request("GET",path)

    def enable_jwt(self,name):
        require(name==MOUNT_NAME,"wrong mount")
        self._request("POST","sys/auth/"+MOUNT_NAME,{"type":"jwt"})

    def install_policy(self,name,text):
        require(name==POLICY,"wrong policy")
        self._request("POST","sys/policies/acl/"+POLICY,{"policy":text})

    def write(self,path,value):
        require(path in (PREFIX+"config",ROLE_PATH),"wrong resource")
        self._request("POST",path,value)
