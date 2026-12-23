"""No credentials. Account terms must come from the independent billing authority."""
import time
import unittest
from unittest.mock import Mock, patch
import stage_pricing as p


class Pricing(unittest.TestCase):
    def setUp(self):
        self.row = p._public("1"*40,"2"*64,"3"*64,"4"*64)
        self.account = "a"*64
        self.terms = p.Terms(self.account,10,int(time.time())+900)
        self.service = Mock()
        self.service.verified_terms.return_value = self.terms
        self.price = p.Pricing(self.account,self.service)

    @patch.object(p,"catalogue",return_value=(7500,5000000))
    def test_same_plan_and_tax(self, read):
        first = self.price.quote(self.row)
        self.assertEqual((first["hourly_tax"],first["monthly_tax"]),(750,500000))
        self.assertEqual(first,self.price.quote(self.row))
        self.service.verified_terms.return_value = p.Terms(self.account,0,self.terms.valid_until)
        with self.assertRaises(RuntimeError):
            self.price.quote(self.row)
        self.service.verified_terms.return_value = self.terms
        with self.assertRaises(RuntimeError):
            self.price.quote(self.row)
        self.assertEqual(read.call_count,3)

    @patch.object(p,"catalogue",return_value=(7500,5000000))
    def test_wrong_account_or_plan(self, read):
        self.service.verified_terms.return_value = p.Terms("d"*64,10,self.terms.valid_until)
        with self.assertRaises(RuntimeError):
            self.price.quote(self.row)
        with self.assertRaises(RuntimeError):
            p.Pricing(self.account,self.service).quote(self.row.replace(b"DROP",b"ACCEPT"))
        self.assertEqual(read.call_count,1)

    @patch.object(p,"_read")
    def test_regional_drift(self, read):
        read.return_value = dict(id=p.SIZE,memory=1024,disk=25600,vcpus=1,transfer=1000,
            region_prices=[dict(id=p.REGION,monthly=6,hourly=p.Decimal("0.009"))])
        with self.assertRaises(RuntimeError):
            p.catalogue()


if __name__ == "__main__":
    unittest.main()
