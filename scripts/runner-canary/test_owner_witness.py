"""No network. Exercise both existing installers against synthetic metadata."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization as pem
import owner_witness as adapter
from test_reconcile_grant import sample, jobs, owner, refused, reconcile


class Observer:
    def __init__(self, fail=None):
        self.reservations, self.confirmed, self.fail = [], [], fail

    def reserve(self, intent):
        self.reservations.append(intent)
        return jobs.digest(intent)

    def current(self, audit):
        return audit == jobs.digest(self.reservations[-1])

    def confirm(self, event):
        assert self.current(event["audit"])
        self.confirmed.append(event)
        return len(self.confirmed) != self.fail


def fixture():
    data = sample()
    plan, observations = data["plan"], data["observations"]
    for i, lane in enumerate(jobs.SERVICES):
        # Synthetic public encoding only. No corresponding private material.
        value = rsa.RSAPublicNumbers(65537, (1 << 3071) + 2*i + 1).public_key()
        plan["keys"][lane] = value.public_bytes(
            pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo).decode()
        observations[jobs.mount(lane) + "/config"][1]["data"]["jwt_validation_pubkeys"] = [
            plan["keys"][lane].strip()]
    approval = data["approval"] = jobs.digest(plan)
    observations["sys/mounts"][1]["data"][jobs.STORE + "/"]["description"] = jobs.PREFIX + approval
    for lane in jobs.LANES:
        for row in (observations["sys/" + jobs.mount(lane)][1]["data"],
                    observations["sys/auth"][1]["data"][jobs.mount(lane)[5:] + "/"]):
            row["description"] = jobs.PREFIX + approval
    current = deepcopy(observations)
    del current["sys/mounts"][1]["data"][jobs.STORE + "/"]
    for lane in jobs.LANES:
        del current["sys/auth"][1]["data"][jobs.mount(lane)[5:] + "/"]
    for entry in data["writes"]:
        current[entry["path"]] = [404, {"errors": []}]
    calls = []

    def transport(method, path, body):
        if method == "GET":
            return tuple(deepcopy(current[path]))
        assert method == "POST" and path not in calls
        calls.append(path)
        if path == "sys/mounts/" + jobs.STORE:
            current["sys/mounts"] = deepcopy(observations["sys/mounts"])
        elif path.startswith("sys/auth/"):
            key = path[len("sys/auth/"):] + "/"
            current["sys/auth"][1]["data"][key] = observations[path][1]["data"]
        else:
            current[path] = deepcopy(observations[path])
        return 204, None

    return data, transport, calls


def main():
    with TemporaryDirectory() as tmp:
        data, request, calls = fixture()
        directory = Path(tmp)
        observer = Observer()
        plan, approval = data["plan"], data["approval"]
        result, writes = adapter.delegate(plan, approval, directory, request, observer, "a"*64)
        saved = data["controls"]["installation"]
        saved.update(keys=plan["keys"], approval=approval, proof=result[0])
        writes += adapter.controls(plan, approval, data["controls"], jobs.digest(data["controls"]),
                                   directory, request, observer, "a"*64)
        data["writes"] = writes
        data["journal"] = {k: adapter._stored(directory, k) for k in data["journal"]}
        view = reconcile(data, independent_pin=jobs.digest(data), nonce=data["nonce"], now=int(time.time()))
        assert len(view["review_only"]) == 15 and not view["uncertain"]
        assert len(calls) == len(observer.confirmed) == 29
    with TemporaryDirectory() as tmp:
        data, request, calls = fixture()
        directory = Path(tmp)
        args = data["plan"], data["approval"], directory, request, Observer(fail=15), "a"*64
        refused(lambda: adapter.delegate(*args))
        assert len(calls) == 15 and (directory / "owner-delegate-14-ack").exists()
        assert not (directory / "owner-delegate-14-observed").exists()
        assert not (directory / "delegate-installed").exists()
    with TemporaryDirectory() as tmp:
        data, request, calls = fixture()
        directory = Path(tmp)
        def lost(method, path, body):
            answer = request(method, path, body)
            if method == "POST" and len(calls) == 15:
                raise RuntimeError("reply lost")
            return answer
        refused(lambda: adapter.delegate(data["plan"], data["approval"], directory, lost, Observer(), "a"*64))
        assert len(calls) == 15 and (directory / "owner-delegate-14-pending").exists()
        assert not (directory / "owner-delegate-14-ack").exists()
    for index in range(14):
        with TemporaryDirectory() as tmp:
            data, request, calls = fixture()
            directory = Path(tmp)
            def wrong(method, path, body):
                result = request(method, path, body)
                if method == "GET" and len(calls) == index + 1:
                    row = result[1]["data"]
                    if index == 0:
                        row[jobs.STORE + "/"]["description"] = "wrong"
                    elif index == 1:
                        row["cas_required"] = False
                    elif index % 2 == 0:
                        row["local"] = True
                    else:
                        row["bound_issuer"] = "wrong"
                return result
            refused(lambda: adapter.delegate(data["plan"], data["approval"], directory, wrong, Observer(), "a"*64))
            assert len(calls) == index + 1 and not (directory / f"owner-delegate-{index:02d}-observed").exists()
    with TemporaryDirectory() as tmp:
        data, request, calls = fixture()
        directory = Path(tmp)
        observer = Observer()
        plan, approval = data["plan"], data["approval"]
        result, writes = adapter.delegate(plan, approval, directory, request, observer, "a"*64)
        data["controls"]["installation"].update(keys=plan["keys"], approval=approval, proof=result[0])
        observer.reserve = lambda _: writes[0]["audit"]
        try:
            adapter.controls(plan, approval, data["controls"], jobs.digest(data["controls"]),
                             directory, request, observer, "a"*64)
        except FileExistsError:
            assert len(calls) == 25
        else:
            raise AssertionError("duplicate control audit accepted")
    print("PASS synthetic complete, interruption, lost reply, 14 first readback refusals, cross-phase replay")


if __name__ == "__main__":
    main()
