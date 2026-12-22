"""Synthetic private registry, no provider calls."""
import unittest
from dataclasses import replace

from payer_mapping import Attribution, Inventory, Ownership, Payer, Period, Resource, resolve, resolve_reservation


class Mapping(unittest.TestCase):
    key = Resource("openai", "project", "api_key", "key_id")
    window = Period(10, 20)
    owner = Ownership("c00001", key, window, "grant", True)
    payer = Payer("c00001", "customer", "contract", "grant", window, "ledger", True)
    inventory = Inventory(window, (owner,), (payer,), True)
    expected = Attribution("customer", "contract", "grant", "grant", "ledger")

    def lookup(self, **changes):
        return resolve("c00001", self.key, self.window, replace(self.inventory, **changes))

    def test_exact_identity_and_evidence(self):
        self.assertEqual(self.lookup(), self.expected)
        for resource in (Resource("cloudflare", "tenant", "r2_bucket", "bucket"),
                         Resource("cloudflare", "tenant", "access_seat", "seat")):
            inventory = replace(self.inventory, ownership=(replace(self.owner, resource=resource),))
            self.assertEqual(resolve("c00001", resource, Period(11, 12), inventory), self.expected)
            for other in (replace(resource, tenant="other"), replace(resource, resource_id="other"),
                          replace(resource, kind="access_seat" if resource.kind == "r2_bucket"
                                  else "r2_bucket")):
                self.assertIsNone(resolve("c00001", other, self.window, inventory))
        self.assertIsNone(resolve("c00002", self.key, self.window, self.inventory))

    def test_missing_partial_and_unverified(self):
        self.assertIsNone(self.lookup(complete=False))
        self.assertIsNone(self.lookup(coverage=Period(10, 19)))
        for field, row in (("ownership", self.owner), ("payers", self.payer)):
            for rows in ((), (row, row), (replace(row, verified=False),),
                         (replace(row, period=Period(11, 20)),),
                         (row, replace(row, verified=False, period=Period(19, 21)))):
                self.assertIsNone(self.lookup(**{field: rows}))

    def test_shared_or_transferred_resource(self):
        bucket = Resource("cloudflare", "tenant", "r2_bucket", "bucket")
        owner = replace(self.owner, resource=bucket)
        other = replace(owner, account="c00002", period=Period(19, 30))
        shared = replace(self.inventory, ownership=(owner, other))
        self.assertIsNone(resolve("c00001", bucket, self.window, shared))
        after = replace(other, period=Period(20, 30))
        adjacent = replace(self.inventory, ownership=(owner, after))
        self.assertEqual(resolve("c00001", bucket, self.window, adjacent), self.expected)
        later = replace(self.payer, account="c00002", customer="second", contract="new", grant_id="next",
                        period=after.period)
        inventory = Inventory(Period(10, 30), (owner, after), (self.payer, later), True)
        self.assertIsNone(resolve("c00001", bucket, Period(19, 21), inventory))
        self.assertIsNone(resolve("c00001", bucket, after.period, inventory))
        self.assertEqual(resolve("c00002", bucket, after.period, inventory).customer, "second")

    def test_payer_transition_and_retired_aliases(self):
        earlier = replace(self.payer, customer="prior", contract="old", grant_id="old", period=Period(0, 10))
        self.assertEqual(self.lookup(payers=(earlier, self.payer)), self.expected)
        self.assertIsNone(self.lookup(payers=(replace(earlier, period=Period(0, 11)), self.payer)))
        for alias in (replace(earlier, customer="customer"), replace(earlier, contract="contract"),
                      replace(earlier, grant_id="grant")):
            self.assertIsNone(self.lookup(payers=(replace(alias, account="c00002"), self.payer)))

    def test_reservation_is_bound_to_the_observed_key_and_payer(self):
        def reserve(at=19, key="key_id", account="c00001", inventory=self.inventory):
            return resolve_reservation(account, "project", key, at, inventory)

        held = reserve()
        self.assertEqual((held.account, held.project, held.key_ref, held.payer),
                         ("c00001", "project", "key_id", self.expected))
        self.assertIsNone(reserve(at=18))
        self.assertIsNone(reserve(at=20))
        self.assertIsNone(reserve(account="c00002"))
        self.assertIsNone(reserve(key="other"))
        next_key = replace(self.owner, resource=replace(self.key, resource_id="replacement"))
        both = replace(self.inventory, ownership=(self.owner, next_key))
        self.assertIsNone(reserve(inventory=both))
        retired = replace(self.owner, period=Period(0, 10))
        rotated = replace(both, ownership=(retired, next_key))
        self.assertIsNone(reserve(inventory=rotated))
        self.assertEqual(reserve(key="replacement", inventory=rotated).key_ref, "replacement")
        self.assertEqual(held.key_ref, "key_id")
        for alias in (replace(retired, account="c00002"),
                      replace(retired, resource=replace(self.key, tenant="other"))):
            reused = replace(both, ownership=(alias, self.owner))
            self.assertIsNone(reserve(inventory=reused))
            self.assertIsNone(resolve("c00001", self.key, self.window, reused))

    def test_key_cannot_follow_a_payer_change_even_on_the_same_account(self):
        old = Period(0, 10)
        for field in ("customer", "contract", "grant_id"):
            prior = replace(self.payer, period=old, **{field: "retired"})
            reused = Inventory(Period(0, 20), (replace(self.owner, period=old), self.owner),
                               (prior, self.payer), True)
            for window in (old, self.window):
                self.assertIsNone(resolve("c00001", self.key, window, reused))
            self.assertIsNone(resolve_reservation("c00001", "project", "key_id", 19, reused))

    def test_invalid_input_rejected_without_identifier_disclosure(self):
        for invalid in (lambda: Period(True, 10), lambda: Period(10, 10),
                        lambda: replace(self.inventory, complete=1),
                        lambda: replace(self.inventory, ownership=iter(())),
                        lambda: replace(self.owner, verified="true"),
                        lambda: replace(self.payer, account="bad account"),
                        lambda: replace(self.key, kind="unknown"),
                        lambda: replace(self.key, resource_id="bad id")):
            with self.assertRaises(ValueError):
                invalid()
        self.assertNotIn("customer", repr(self.lookup()))


if __name__ == "__main__":
    unittest.main()
