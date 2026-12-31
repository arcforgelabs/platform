"""Exact reviewed directory pairs for npm test/build reuse only.

The source comparison covered private ab9ecae0 and public 6ee2c262. Public
copies omit README, docs or release scripts that these npm commands do not
read. Bitwarden differs only in its separate e2e folder. That check remains
private. A change anywhere inside either plugin invalidates its pair.
"""
# Only use a group after core-proof.py verifies its run and workflow.
# Each item is (plugin, private tree, public tree).
GROUPS = {
    "Test and build (review and field work)": (
        ("deputy", "00038cf2e8942be4aa6a760b43908e44e5df8452", "794b9ba36ff86d2d30e867dd419ca47311d555e7"),
        ("field", "c8a44552a58206b1ce092e3b3062c3675fe3703c", "9ea9fae61a334578a98d768d0c488c42c2eb8c51"),
    ),
    "Test and build (accounts and support)": (
        ("flow", "186edd4a77ad4c41a69988263d7ad17ad91bc6b7", "ec8201f2d15f48bff6ebf7a30eac055105ff2d2b"),
    ),
    "Test and build (desktop and tools)": (
        ("bitwarden", "045a2de3b37383d25da40922f168998d63f721c0", "ed00f89500106c2b23720e729e121754eafe37dc"),
        ("chatwoot", "1378216094687b746beb2383d9d3e80e8342c9f8", "ac81d3be06cb7d36ddec2db1f1af218af366d37d"),
        ("coordinator", "312c66c443f7394656d663277b24af3223c9248a", "6cf5b7fd5b662ce8b0a37dc08f0704a02d4e37c9"),
        ("local-browser", "d3f807614b1a16e25e09ec7b1bcbf6fcd6aeaf7d", "eef2ebefd6d1b878a7ee0fc4e1815bf392343bad"),
        ("maintenance", "aeafa3760e3e6625a3dd1a36910725884624d77c", "28a8fcf73b550f6f167f52eae7f9bffcf988fb30"),
        ("model-instructions", "fdbed1dbb564a808951ca7853147d0ecfe9be0e0", "b3842f8278baf4006917c1e0829a76c1715fb5d5"),
    ),
}


def matches(local, public, group):
    """Return npm checks covered by this one successful matrix job."""
    return [
        name for name, private_tree, public_tree in GROUPS.get(group, ())
        if local.get(f"extensions/{name}") == ("040000", private_tree)
        and public.get(f"extensions/{name}") == ("040000", public_tree)
    ]
