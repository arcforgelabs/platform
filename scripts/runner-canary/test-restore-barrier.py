"""Clock-controlled checks for the inactive independent restore gate."""
import unittest
from unittest.mock import patch

import restore_barrier as restore


class Delay(unittest.TestCase):
    def setUp(self):
        self.now = 1000.5
        self.lag = 0
        self.address = "100.64.0.10"
        self.until = 1400
        self.complete = True
        self.plan = dict(address="100.64.0.9",restore_address=self.address,installation={"subject":"example"})
        self.pin = restore.digest(self.plan)
        with patch.object(restore.control,"role"):
            self.barrier = restore.Barrier(self.plan,self.pin,self.host,self.observe)
        for name in ("time","monotonic"):
            timer = patch.object(restore.time,name,side_effect=lambda:self.now)
            timer.start()
            self.addCleanup(timer.stop)

    def host(self):
        self.now += self.lag
        return self.address

    def observe(self,pin,nonce):
        return dict(nonce=nonce, installation=pin, as_of=int(self.now)-1, complete=self.complete,
            github_paused=True, issuer_paused=True, signers_paused=True, policy_absent=True,
            pending=[], uncertain=[], since=999, pause_id="pause",
            last_expiry=dict(assertions=1000, sessions=1000, providers=self.until))

    def test_clock(self):
        self.assertFalse(self.barrier.sample())
        self.now += 489
        self.assertFalse(self.barrier.sample())
        self.now += 1
        self.assertTrue(self.barrier.sample())
        self.assertEqual(self.barrier.ready_at,1491)

    def test_long_provider_expiry(self):
        self.until = 1600
        self.assertFalse(self.barrier.sample())
        self.now += 601
        self.assertFalse(self.barrier.sample())
        self.now += 1
        self.assertTrue(self.barrier.sample())

    def test_refuse(self):
        for field,value in (("address","100.64.0.9"),("lag",6),("complete",False),("until",1500)):
            with self.subTest(field=field):
                with patch.object(restore.control,"role"):
                    barrier = restore.Barrier(self.plan,self.pin,self.host,self.observe)
                self.assertFalse(barrier.sample())
                self.now += 500
                with patch.object(self,field,value), self.assertRaises(RuntimeError):
                    barrier.sample()
                with self.assertRaises(RuntimeError):
                    barrier.sample()


if __name__ == "__main__":
    unittest.main()
