import time
import unittest
from copy import deepcopy

from resolve import resolve


class Lookup(unittest.TestCase):
    def setUp(self):
        host, box, account = "prod-gw-b00001-02", "b00001", "c00001"
        key = "SHA256:" + "A" * 43
        server = "11111111-1111-1111-1111-111111111111"
        tunnel = "22222222-2222-2222-2222-222222222222"
        ip = "192.0.2.1"
        self.names = dict(account=account, agent="Test")
        self.link = "https://platform.arcforge.au/customize?account=c00001&agent=a1"
        row = dict(computerId=box, agentId="a1", label="Test", canInspect=True,
                   generation=2, gatewayId="g1")
        self.data = dict(
            readAt=time.time(),
            picker=dict(accountId=account, agents=[row], customize=True,
                        expiresAt=time.time() * 1000 + 60000),
            gateways={box: dict(account=account, host=host, linode_id=None, server_id=server,
                                public_ips=[ip], tunnel_id=tunnel, support_open=True,
                                ssh_group_support=False, support_expiry="20990101000000")},
            ownership=dict(owner="arcforgelabs", active=True, account=account, box=box,
                           generation=2, gatewayId="g1", server_id=server, hostKey=key),
            recovery=dict(server_id=server, host=host, hostKey=key, independent=True, admin=True),
            vultr=dict(id=server, label=host, main_ip=ip, status="active", power_status="running"),
            tunnel=dict(id=tunnel, status="healthy"),
            route=dict(network=ip + "/32", tunnel_id=tunnel),
            access=[dict(hostname=host, tags=dict(instance=server), ip=dict(ipv4=dict(ip_addr=ip)))],
        )

    def test_exact(self):
        result = resolve(self.data, **self.names)
        self.assertEqual(result["box"], "b00001")
        self.assertEqual(result, resolve(self.data, link=self.link))
        self.data["picker"]["agents"].append(dict(self.data["picker"]["agents"][0], agentId="a2"))
        with self.assertRaises(ValueError):
            resolve(self.data, **self.names)
        self.assertEqual(result, resolve(self.data, link=self.link))

    def test_mismatches(self):
        for group, key, value in [
            ("ownership", "owner", "customer"), ("ownership", "active", False),
            ("ownership", "generation", 1), ("recovery", "hostKey", "different"),
            ("recovery", "independent", False), ("recovery", "admin", False),
            ("tunnel", "id", "old"), ("route", "network", "192.0.2.0/24"),
            ("vultr", "id", "old"), ("picker", "expiresAt", 1)
        ]:
            data = deepcopy(self.data)
            data[group][key] = value
            with self.subTest(group=group, key=key), self.assertRaises(ValueError):
                resolve(data, **self.names)

    def test_links_and_targets(self):
        for link in (self.link + "&agent=a2", self.link.replace(".au", ".invalid"),
                     self.link.replace("c00001", "c00002")):
            with self.assertRaises(ValueError):
                resolve(self.data, link=link)
        self.data["access"] *= 2
        with self.assertRaises(ValueError):
            resolve(self.data, **self.names)
        self.data.update(access=[], route=None)
        self.assertFalse(resolve(self.data, **self.names)["targetPresent"])


if __name__ == "__main__":
    unittest.main()
