"""Private operator wheels only. Never copy to the recovery host."""
from hashlib import sha256
from pathlib import Path
import stat
import sys

LIB = Path("/usr/lib/writerstage")
PINS = {
    "botocore-1.45.6-py3-none-any.whl": "60cb9947081ac55aff1c9a8de6adfb5e54a3684d927719c76ced6a3112d9c846",
    "jmespath-1.1.0-py3-none-any.whl": "a5663118de4908c91729bea0acadca56526eb2698e83de10cd116ae0f4e97c64",
    "python_dateutil-4.0.0-py3-none-any.whl": "a5e246f79eb80475e691bf93862cead98decd8a498cf53ba0516fcdc0f50dc1c",
    "tzdata-2026.6-py2.py3-none-any.whl": "0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec",
    "urllib3-2.8.1-py3-none-any.whl": "12e17a1ecf5a4b92c85b50e43c624b039033bf0ffadb98f77cd8e53fa57b0435",
}


def wheels(folder):
    out = {}
    for name, digest in PINS.items():
        path = folder / name
        if not stat.S_ISREG(path.lstat().st_mode):
            raise RuntimeError("Expected regular wheel")
        data = path.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise RuntimeError("Wrong operator wheel")
        out[LIB / name] = data
    return out


def activate():
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise RuntimeError("Expected private interpreter")
    for path in (LIB, *LIB.parents):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
            raise RuntimeError("Unsafe operator directory")
    for name in PINS:
        info = (LIB / name).lstat()
        if (info.st_uid or info.st_gid or info.st_nlink != 1
                or info.st_mode != stat.S_IFREG | 0o644):
            raise RuntimeError("Unsafe operator wheel")
    if {"botocore", "jmespath", "dateutil", "urllib3", "tzdata"}.intersection(sys.modules):
        raise RuntimeError("Operator libraries already loaded")
    paths = [str(path) for path in wheels(LIB)]
    sys.path[:0] = paths
    from botocore.auth import S3SigV4Auth, S3SigV4QueryAuth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials
    for module, obj in tuple(sys.modules.items()):
        if module.split(".")[0] in {"botocore", "jmespath", "dateutil", "urllib3", "tzdata"}:
            if getattr(getattr(obj, "__loader__", None), "archive", None) not in paths:
                raise RuntimeError("Expected pinned operator dependency")
