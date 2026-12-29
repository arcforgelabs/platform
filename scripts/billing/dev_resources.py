"""One managed Vultr deployment. Authenticated reads only, no token or transport here."""
from dataclasses import dataclass
from uuid import UUID

from router_runtime import Held, require


@dataclass(frozen=True)
class Resources:
    instance: str
    disk: str
    firewall: str

    def check(self):
        ids = (self.instance, self.disk, self.firewall)
        require(len(set(ids)) == 3 and all(str(UUID(x)) == x and UUID(x).int for x in ids))

    def verify(self, box, read, *, gone):
        """Require direct evidence AND complete inventories for all three resources.

        The gateway supplies the same private plan reader for every request.
        No provider response or provider identifier belongs in an error message.
        """
        try:
            self.check()
            label = "prod-gw-" + box + "-01"
            targets = (
                ("instances", "instances", self.instance, "label", label),
                ("blocks", "blocks", self.disk, "label", label + "-worktrees"),
                ("firewalls", "firewall_groups", self.firewall, "description",
                 label + ": no inbound rule (tofu/customers)"),
            )
            for endpoint, group, key, field, name in targets:
                path = "/v2/" + endpoint
                status, detail = read(path + "/" + key)
                if gone:
                    require(status == 404 and type(detail["error"]) is str
                            and "not found" in detail["error"].lower())
                else:
                    require(status == 200)
                    self._match(group, detail[group[:-1]], key, field, name)
                status, page = read(path + "?per_page=500")
                rows = page[group]
                meta = page["meta"]
                require(status == 200 and type(rows) is list and type(meta["total"]) is int
                        and meta["total"] == len(rows) == len({r["id"] for r in rows})
                        and meta["links"]["next"] in ("", None))
                matches = []
                for row in rows:
                    require(type(row[field]) is str and type(row["id"]) is str and row["id"])
                    related = (group == "blocks" and row["attached_to_instance"] == self.instance
                               or group == "instances" and row["firewall_group_id"] == self.firewall)
                    if row["id"] == key or row[field] == name or related:
                        matches.append(row)
                if gone:
                    require(not matches)
                else:
                    only, = matches
                    self._match(group, only, key, field, name)
            return True
        except Exception:
            pass
        raise Held("dev resource proof unavailable")

    def _match(self, group, row, key, field, name):
        require(row["id"] == key and row[field] == name)
        if group == "instances":
            require(row["firewall_group_id"] == self.firewall and row["region"] == "syd")
        if group == "blocks":
            require(row["attached_to_instance"] == self.instance and row["region"] == "syd"
                    and row["size_gb"] == 40 and row["block_type"] == "high_perf")


def _checks(plan, prefix, creating):
    pending = [check for check in plan.get("checks") or [] if check["status"] != "pass"]
    if not pending:
        return
    # OpenTofu validates the freshly generated tunnel input during apply.
    # Only that single deferred validation can be pending on a create.
    check, = pending
    name = "module.team_cloud.module.edge"
    require(creating and check["status"] == "unknown" and check["address"] == dict(
        kind="var", module=name, name="tunnel_secret", to_display=name + ".var.tunnel_secret"))
    instance, = check["instances"]
    edge = prefix + "module.edge"
    require(instance["status"] == "unknown" and instance["address"] == dict(
        module=edge, to_display=edge + ".var.tunnel_secret"))
    args = plan["configuration"]["root_module"]["module_calls"]["team_cloud"]["module"][
        "module_calls"]["edge"]["expressions"]
    require(args["token_from_secret"]["constant_value"] is True and args["tunnel_secret"] == dict(
        references=["random_bytes.tunnel_secret.base64", "random_bytes.tunnel_secret"]))
    source, = (row for row in plan["resource_changes"] if row["address"] == prefix + "random_bytes.tunnel_secret")
    require(source["type"] == "random_bytes" and source["change"]["actions"] == ["create"]
            and source["change"]["after"]["length"] == 32 and source["change"]["after"].get("base64") is None
            and source["change"]["after_unknown"]["base64"] is True)


def check_plan(runner, pin, plan, *, sku, expected_digest, resources=None):
    """Use the installed order runner on the exact reviewed one-box saved plan.

    The operator supplies the independently approved SKU and phase-specific
    digest. A bucket must never be included in this backup-free order.
    """
    try:
        from dev_credit import ACCOUNT
        pin.validate()
        box = pin.box_id
        build = "team-cloud"
        require(pin.account_id == ACCOUNT and pin.build and pin.backup_hourly_e8 is None)
        require(sku in runner.BUILDS[build]["plans"] and runner.grant_digest(plan) == expected_digest)
        require(not any(plan.get(k) for k in ("resource_drift", "errored", "action_invocations", "deferred_changes"))
                and plan.get("complete") is not False and plan.get("applyable") is not False)
        prefix = 'module.team_cloud["' + box + '"].'
        _checks(plan, prefix, resources is None)
        label = "prod-gw-" + box + "-01"
        if resources is None:
            runner.check_grant_plan(plan, box, build, sku)
        else:
            require(type(resources) is Resources)
            resources.check()
            runner.check_removal_plan(plan, box, build)
            require(runner.removal_host_id(plan, box, build) == resources.instance)
        side = "after" if resources is None else "before"
        records = {}
        for row in plan["resource_changes"]:
            if row["mode"] == "data" and row["change"]["actions"] in (["read"], ["no-op"]):
                continue
            change = row["change"]
            require(row["mode"] == "managed" and row["address"].startswith(prefix)
                    and row["address"] not in records and not row.get("previous_address")
                    and not row.get("deposed") and not change.get("importing")
                    and row["type"] != "cloudflare_r2_bucket"
                    and change["actions"] == (["create"] if resources is None else ["delete"]))
            records[row["address"]] = change[side]
        host = records[prefix + "vultr_instance.gateway"]
        disk = records[prefix + "vultr_block_storage.worktrees"]
        firewall = records[prefix + "vultr_firewall_group.gateway"]
        require(host["label"] == host["hostname"] == label and host["plan"] == sku
                and host["region"] == disk["region"] == "syd" and host["backups"] == "disabled"
                and sorted(host["tags"]) == sorted(["customer", "env:prod", "role:gw",
                                                    "client:" + ACCOUNT, "box:" + box])
                and disk["label"] == label + "-worktrees" and disk["size_gb"] == 40
                and disk["block_type"] == "high_perf"
                and firewall["description"] == label + ": no inbound rule (tofu/customers)")
        if resources is None:
            # IDs on a fresh stack must be unknown until apply and refer to
            # the two resources in this exact reviewed team_cloud module.
            module = plan["configuration"]["root_module"]["module_calls"]["team_cloud"]["module"]
            for address, field, target in (
                    ("vultr_instance.gateway", "firewall_group_id", "vultr_firewall_group.gateway"),
                    ("vultr_block_storage.worktrees", "attached_to_instance", "vultr_instance.gateway")):
                resource, = (r for r in module["resources"] if r["address"] == address)
                expr = resource["expressions"][field]
                refs = expr["references"]
                change, = (r["change"] for r in plan["resource_changes"] if r["address"] == prefix + address)
                require(set(expr) == {"references"} and type(refs) is list and target + ".id" in refs
                        and set(refs) <= {target, target + ".id"}
                        and change["after"].get(field) is None and change["after_unknown"][field] is True)
        else:
            require(Resources(host["id"], disk["id"], firewall["id"]) == resources
                    and host["firewall_group_id"] == resources.firewall
                    and disk["attached_to_instance"] == resources.instance)
            require(sum(x["type"].startswith("vultr_") for x in runner.changes(plan)) == 3)
        return runner.box_state(box)
    except Exception:
        pass
    raise Held("dev saved plan rejected")
