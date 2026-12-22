"""Offline job packaging and provider readback checks."""
import unittest

import cloud_jobs as jobs


class Packaging(unittest.TestCase):
    def setUp(self):
        self.pins = {lane: f"sha256:{index:064x}" for index, lane in enumerate(jobs.LANES, 1)}

    def job(self, lane):
        url, body = jobs.requests(self.pins)[lane]
        self.assertEqual(url, f"https://run.googleapis.com/v2/{jobs.PARENT}/jobs?jobId=writer-{lane}")
        return dict(name=f"{jobs.PARENT}/jobs/writer-{lane}", generation="1", observedGeneration="1",
                    terminalCondition=dict(state="CONDITION_SUCCEEDED"), **body)

    def test_independent_lanes(self):
        for lane, pin in self.pins.items():
            job = self.job(lane)
            task = job["template"]["template"]
            self.assertEqual(task["serviceAccount"], f"writer-{lane}@arcforge-runner-2059.iam.gserviceaccount.com")
            self.assertEqual(task["containers"][0]["image"], f"{jobs.REPOSITORY}/writer-{lane}@{pin}")
            self.assertEqual((task["timeout"], task["maxRetries"]), ("600s", 0))
            self.assertEqual(task['containers'][0]['command'],
                             ['/usr/local/bin/python3', '-I', '-B', '/opt/writer/writer-' + lane])
            self.assertTrue(jobs.verify_job(lane, self.pins, job))

    def test_pins(self):
        for bad in ({}, self.pins | dict(github=self.pins["cleanup"]),
                    self.pins | dict(inspector=self.pins["cleanup"]), self.pins | dict(cleanup="latest")):
            with self.assertRaises(RuntimeError):
                jobs.requests(bad)

    def test_readback(self):
        for change in (dict(observedGeneration="2"), dict(executionCount=1), dict(reconciling=True),
                       dict(deleteTime="pending"), dict(terminalCondition=dict(state="CONDITION_FAILED"))):
            with self.assertRaises(RuntimeError):
                jobs.verify_job("cleanup", self.pins, self.job("cleanup") | change)
        for change in (dict(serviceAccount="other"), dict(maxRetries=1), dict(timeout="601s"),
                       dict(maxRetries=False), dict(volumes=[{}])):
            job = self.job("cleanup")
            job["template"]["template"].update(change)
            with self.assertRaises(RuntimeError):
                jobs.verify_job("cleanup", self.pins, job)
        for change in (dict(env=[{}]), dict(command=["override"]), dict(image="other")):
            job = self.job("cleanup")
            job["template"]["template"]["containers"][0].update(change)
            with self.assertRaises(RuntimeError):
                jobs.verify_job("cleanup", self.pins, job)


if __name__ == "__main__":
    unittest.main()
