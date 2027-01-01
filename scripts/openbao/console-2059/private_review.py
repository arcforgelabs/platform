"""Release-specific in-process checks. No provider, network or approval authority."""
import console_route as route


PRIOR = route.Artifacts(
    "d50f2518ae8ff17b587174181e36cfe41fe8ff3c",
    "6cad824b89a34cff0cd87dfcfd03dc9e6b26b5ba8770d8971090fb82370ee5d3",
    "73b1be93f0a8b4ef31140eb451bed6a4c76e340c2623cd6bb0d8357bfe976a33",
    "c43b81057c21c7dadfd47105aff94dc78b2ac00ba93e96e85bfb6bf90a969873")
DESIRED = route.Artifacts(
    "cb9a7e723877c238e6d3acc125f623a875baffc5",
    "1cc736ac6fe664f3052d38ccea21a969ffa5f45ddb62f8193c5e2c6f8af1b9bf",
    "37e4d997e9c437ecb126126645b9a5a445f52050d5a1562a2b6a81600a133b90",
    "febd0bfa5e2cafa1c6d67df006a5dfade56aebe1ee5bfbdf8ac6633021c5ea7e")
CONFIRMATION = "366fdc890dd13b07335d4af441449896d7999df1647fbb5df06ccd204be22e7e"
VERSION = "358015f8-7204-4e71-bf7e-59e0b6804c25"


def inspect_private(order, plan):
    """Run inside the private process. Never serialize inputs or errors."""
    try:
        if (type(order) is not route.Order or order.prior != PRIOR or order.desired != DESIRED
                or order.run != 53078342034 or order.confirmation != CONFIRMATION
                or order.baseline_version != VERSION or order.recovery_of is not None):
            return None
        route.compare(plan, PRIOR, DESIRED)
        inventory = route.POLICY["console_listing_plan"](plan)[0][0]
        rows = plan["resource_changes"]
        if len({row["address"] for row in rows}) != len(rows) or len(inventory) != 4:
            return None
        worker, = (row for row in rows if row["address"] == route.WORKER)
        bindings = worker["change"]["after"]["bindings"]
        if len(bindings) != 45 or any(item["name"].startswith(
                ("LEGAL_RELEASE", "TARGET2_", "PAYG_TEST_", "PG_BACKUP", "SANDBOX_"))
                for item in bindings):
            return None
        return route.canonical(dict(scope=order.scope, run=53078342034, operation="worker-assets",
                                    creates=0, updates=1, destroys=0, bindings=45, listings=4))
    except Exception:
        return None
