"""Reviewed inputs for Core's simulated gateway checks.

Core substitutes synthetic hostnames, IDs and addresses. Its recommended
settings tasks match through the final decision the three merge tests run.
Plugin tasks match, as do the CLI versions, catalog, and Ansible wheel.
The private job still exercises its own integration and release scenarios.

Refresh only after comparing both suites. Any drift runs all private tests.
"""
ROLE = "ansible/roles/openclaw-gateway/"
PUBLIC = {"components/gateway-setup": ("040000", "08f85fc3a4f275cb4da1e9214b1e945b3e98a593")}
PRIVATE = {
    "versions.yaml": ("100644", "d673493f255a301406a878bd2e2b31ddf4e21c25"),
    "scripts/install-ansible": ("100755", "ada8734002cdc35d7e93386187f84abc7c55c996"),
    ROLE + "defaults": ("040000", "7ef7f1a6f5a13f355aa4b44b83762107dccd5db7"),
    ROLE + "vars": ("040000", "f76c756fdc799132d47e06d25cbc04d5eaec7620"),
    ROLE + "meta": ("040000", "6dda9f860fc5b0229a6ab9b21548c5a3e3dc3b62"),
    ROLE + "handlers": ("040000", "827aaa1ee4729abd3a86e533e6fd3b61928b2530"),
    ROLE + "filter_plugins": ("040000", "2b144c69e839d47a9a75a5caf07f7c5290167498"),
    ROLE + "templates": ("040000", "8f14a8866891d498867d5cdf799a5f31f6486556"),
    ROLE + "files/managed-plugins.json": ("100644", "569579ddb3bb1a4dc2b53d52c269492e98b3b671"),
    ROLE + "files/provision-staff-roles.py": ("100644", "121f489e8aba37408a3eb6be583dee5ad60cbf41"),
    ROLE + "files/merge-secrets.py": ("100644", "a41148a7ccb944fbfecb76036300988f92854ad0"),
    ROLE + "tasks/plugins.yml": ("100644", "22068e03e8003eff0810939c39c8f1d42ccb59fa"),
    ROLE + "tasks/bitwarden.yml": ("100644", "819b566c1a4a75c07ec80815ed2fb3762aba9837"),
    ROLE + "tasks/hubspot.yml": ("100644", "9e4f3622e2b254415623e6f94707094a8a4a4a64"),
    ROLE + "tasks/managed-plugins.yml": ("100644", "da16f545d530bacd62224cdb0ef40459e6aa7d62"),
    ROLE + "tasks/recommended-setup.yml": ("100644", "954cc15890d1a4a7f957e469082b0c7a65103840"),
    ROLE + "tests/recommended-setup-vars.yml": ("100644", "c3948a96a9f406319f8a907650134cd217194c2b"),
    ROLE + "tests/test-recommended-setup.sh": ("100755", "19ac30241c22dc191c8574b4966b424d6e2980f5"),
    ROLE + "tests/test-default-model.py": ("100755", "0c9da3bb06440ce70e01c51d9ef8e890bf95e71b"),
    ROLE + "tests/test-sandbox-choice.py": ("100755", "ce594cc42af3c54c5636d7e0a70c061dd60eb727"),
    ROLE + "tests/test-box-settings.py": ("100644", "1412ea3588d396a2c086b3df35fd144c3982b07b"),
    ROLE + "tests/test-plugin-drift.py": ("100644", "f2f3ea0a18a797797f546ba61a654e204460fcda"),
    ROLE + "tests/test-merge-secrets.py": ("100644", "726b6675d6b6efe44814337623f002c1c396059d"),
    ROLE + "tests/test-staff-role-provisioning.py": ("100644", "bcb22363a78f807ef6fd0c1209568ed6ec39bdb4"),
}


def matches(local, public):
    # A new role plugin or root config can affect Ansible without changing
    # the named tasks. Require a new review before using the projection.
    allowed = {"defaults", "vars", "meta", "handlers", "filter_plugins", "templates",
               "files", "tasks", "tests", "README.md", "managed-plugins.md"}
    return ("ansible.cfg" not in local
            and all(p[len(ROLE):].split("/")[0] in allowed for p in local if p.startswith(ROLE))
            and all(local.get(p) == entry for p, entry in PRIVATE.items())
            and all(public.get(p) == entry for p, entry in PUBLIC.items()))
