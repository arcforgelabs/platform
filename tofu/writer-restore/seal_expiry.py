"""Build only in reviewed source, never on the gateway. No live inputs or arguments."""
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import re

import stage_package as package
import stage_unit as unit
import remove_expiry as inverse
import stage_service as service

_need = service._need


def digest(body):
    return sha256(body).hexdigest()


def assemble(staff_pin, wheel_dir=None):
    _need(type(staff_pin) is str and re.fullmatch("[0-9a-f]{64}", staff_pin)
          and staff_pin != "0" * 64)
    root = Path(package.__file__).resolve().parent
    fragment, workers = package.build(wheel_dir)
    ids = dict(zip(unit.ROLES,range(721,726),strict=True))
    files = package.manifest(workers)
    local = SimpleNamespace(unit_sha256=digest(fragment), worker_uids=ids, worker_gids=ids,
                            entry_hashes={p.name:d for p,(_,d) in files.items() if p.parent==unit.BASE})
    proof = package._proof(local, files)
    timer = (root / (inverse._TIMER+".in")).read_bytes()
    target = (root / (inverse._SERVICE+".in")).read_bytes()
    pins = dict(PACKAGE=proof, FRAGMENT=local.unit_sha256, TIMER=digest(timer),
                EXPIRY=digest(target), STAFF_SHA256=staff_pin)
    raw = (root/"package_expiry.py").read_text(encoding="ascii")
    for before,after in (("PACKAGE = FRAGMENT = TIMER = EXPIRY = None",
                          "\n".join(k+" = "+repr(pins[k]) for k in ("PACKAGE","FRAGMENT","TIMER","EXPIRY"))),
                         ("STAFF_SHA256 = None","STAFF_SHA256 = "+repr(staff_pin))):
        _need(raw.count(before)==1)
        raw = raw.replace(before,after)
    compile(raw, "package_expiry.py", "exec")
    payload = {"package_expiry.py":raw.encode("ascii"),
               "withdraw":(root/"writerstage-expiry-withdraw.py").read_bytes(),
               "stage_service.py":(root/"stage_service.py").read_bytes(),
               "stage_unit.py":(root/"stage_unit.py").read_bytes()}
    _need(set(payload)==inverse._FILES)
    return pins, payload, timer, target
