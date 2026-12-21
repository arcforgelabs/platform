"""Offline Cloud Run boundary checks. No real metadata or credentials."""
import json
import os
from unittest.mock import patch

import cloud_signer as cloud


def check(lane, fault=""):
    job = "writer-" + lane
    account = f"{job}@{cloud.kms.PROJECT}.iam.gserviceaccount.com"
    env = dict(CLOUD_RUN_JOB=job, CLOUD_RUN_EXECUTION=job + "-abc12", CLOUD_RUN_TASK_COUNT="1",
               CLOUD_RUN_TASK_INDEX="0", CLOUD_RUN_TASK_ATTEMPT="0")
    if fault.startswith(("CLOUD_RUN_", "GOOGLE_")):
        env[fault] = "unexpected"
    calls = []
    paths = {
        "project/project-id": cloud.kms.PROJECT,
        "project/numeric-project-id": "123",
        "instance/region": "projects/123/regions/australia-southeast1",
        "instance/service-accounts/default/email": account,
        "instance/service-accounts/default/token": json.dumps(dict(
            token_type="Bearer", expires_in=5 if fault == "short" else 3600, access_token="example")),
    }

    class Metadata:
        def __init__(self, host, timeout):
            assert host == "metadata.google.internal" and timeout == 2

        def request(self, method, path, headers):
            assert method == "GET" and headers == {"Metadata-Flavor": "Google"}
            assert path.startswith("/computeMetadata/v1/")
            self.path = path.removeprefix("/computeMetadata/v1/")
            assert self.path in paths
            calls.append(self.path)

        def getresponse(self):
            self.status = 302 if fault == "redirect" else 200
            return self

        def getheader(self, name):
            assert name == "Metadata-Flavor"
            return None if fault == "header" else "Google"

        def read(self, size):
            assert size == 16385
            if fault == "oversize":
                return b"x" * size
            if fault == self.path.split("/")[-1]:
                return b"unexpected"
            return paths[self.path].encode()

        def close(self):
            calls.append("close")

    def exchange(*args):
        assert args[0] == lane and args[7] == "reserve"
        assert not any(p.endswith("/token") for p in calls)
        if fault == "denied":
            raise ValueError("private input")
        assert args[8]("wrong" if fault == "wrong" else account) == "example"
        return "receipt"

    with patch.dict(os.environ, env, clear=True), patch.object(cloud, "HTTPConnection", Metadata), \
            patch.object(cloud.kms, "exchange", exchange):
        try:
            result = cloud.exchange(lane, 1, {}, None, None, {}, None, "reserve", None)
        except RuntimeError as error:
            assert fault and str(error) == "Cloud signer stopped. Reconcile before proceeding."
            assert error.__context__ is None
        else:
            assert not fault and result == "receipt"
        assert calls.count("close") * 2 == len(calls)
        assert sum(p.endswith("/token") for p in calls) == int(fault in ("", "short", "token"))


if __name__ == "__main__":
    for lane in cloud.kms.jobs.SERVICES:
        check(lane)
    for fault in ("CLOUD_RUN_JOB", "CLOUD_RUN_EXECUTION", "CLOUD_RUN_TASK_INDEX", "CLOUD_RUN_TASK_COUNT",
                  "CLOUD_RUN_TASK_ATTEMPT", "GOOGLE_APPLICATION_CREDENTIALS", "project-id", "numeric-project-id",
                  "region", "email", "header", "oversize", "redirect", "short", "token", "wrong", "denied"):
        check("cleanup", fault)
    check("other", "unknown")
    print("Cloud Run identity checks passed.")
