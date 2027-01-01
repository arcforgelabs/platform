from test_bootstrap import snapshot
import unittest
from unittest.mock import Mock,patch
from endpoint import local_identity

class Test(unittest.TestCase):
    def test_private_pair(self):
        self.enterContext(patch("endpoint.memory_only"))  # Synthetic keys only.
        snap=snapshot()
        trusted=Mock()
        trusted.current.return_value=trusted.private_binding.return_value=True
        with local_identity(snap,False) as (runner,client), local_identity(snap,True) as (owner,server):
            trusted.pinned_pair.return_value=runner,owner
            (a,pin),(b,peer)=client(trusted),server(trusted)
            self.assertEqual(pin,peer)
            with self.assertRaises(ValueError):client(trusted)
        self.assertEqual(a.call(b"test",lambda f:b.serve(f,lambda d:d)),b"test")
