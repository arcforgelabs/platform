"""No network calls, provider identities or actual job dispatch."""
import unittest
from compute_route import choose


class Routing(unittest.TestCase):
    def test_budget_stop_precedes_dispatch(self):
        settings = dict(RUNNER_CANARY_GITHUB_BUDGET="available", RUNNER_CANARY_FALLBACK="blacksmith")
        op = "qualify"
        self.assertEqual(choose(op, settings), "github")
        self.assertEqual(choose(op, settings, blocked=True), "blacksmith")
        self.assertEqual(choose(op, dict(settings, RUNNER_CANARY_GITHUB_BUDGET="blocked")), "blacksmith")
        self.assertEqual(choose(op, dict(settings, PLATFORM_CI_RUNNER="blacksmith")), "blacksmith")

    def test_actions_configuration_case(self):
        settings = dict(RUNNER_CANARY_GITHUB_BUDGET="AVAILABLE", RUNNER_CANARY_FALLBACK="Boat")
        self.assertEqual(choose("qualify", settings), "github")
        self.assertEqual(choose("qualify", settings, blocked=True), "boat")
        self.assertEqual(choose("qualify", dict(PLATFORM_CI_RUNNER="Blacksmith")), "blacksmith")

    def test_no_implicit_spend_or_arbitrary_labels(self):
        for value in ("", "local", "self-hosted", "arcforge-ci", "github", "boat-large"):
            with self.assertRaises(ValueError):
                choose("qualify", dict(RUNNER_CANARY_FALLBACK=value))
        self.assertEqual(choose("qualify", dict(RUNNER_CANARY_FALLBACK="boat")), "boat")

    def test_no_new_production_identity(self):
        for operation in ("create", "verify", "policy", "remove", "plan", "reconcile"):
            for provider in ("boat", "local", "self-hosted", "blacksmith"):
                with self.assertRaises(ValueError):
                    choose(operation, dict(PLATFORM_CI_RUNNER=provider, RUNNER_CANARY_FALLBACK=provider))


if __name__ == "__main__":
    unittest.main()
