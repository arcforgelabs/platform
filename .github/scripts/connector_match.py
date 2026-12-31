"""Match only the disposable connector package lifecycle test."""

_CONNECTOR_ROOT = "components/connector-package/"
_CONNECTOR_FILES = {
    "scripts/install-ansible": ("100755", "ada8734002cdc35d7e93386187f84abc7c55c996"),
    "ansible/roles/gateway-runner/tasks/cloudflared.yml":
        ("100644", "b49e99f41afeb431b530f32d8a44a609b8b34d69"),
    "ansible/roles/gateway-runner/tests/cloudflared-package-test.sh":
        ("100644", "a5b45946631c07e240156e3bbd0fc481f93faf0a"),
    "ansible/roles/gateway-runner/tests/cloudflared-package-test.py":
        ("100644", "03ea87b6c4682dfbef010dec4eda66e6e3c3e028"),
}


def connector_matches(private, public):
    """Require reviewed (mode, Git blob SHA) pairs in both complete trees.

    This Docker step imports cloudflared.yml directly. The separate contract
    test traverses the private role's main.yml and must still run privately.
    Pin both versions files because the public one contains only the matching
    packages.cloudflared and python.ansible-core entries. Review both before
    refreshing either pin. A successful trusted run is checked separately.
    """
    if public.get(".github/workflows/connector-package.yml") != (
            "100644", "7ff19506e73ea8fafa350b535cb4f07cdba826d6"):
        return False
    if private.get("versions.yaml") != ("100644", "d673493f255a301406a878bd2e2b31ddf4e21c25"):
        return False
    if public.get(_CONNECTOR_ROOT + "versions.yaml") != (
            "100644", "5ec798e38a741efcf7b4a9dcb5a8afb7a848735e"):
        return False
    # The container invokes the installer through python3 in both trees.
    return all(private.get(path) == expected and
               public.get(_CONNECTOR_ROOT + path) == ("100644", expected[1])
               for path, expected in _CONNECTOR_FILES.items())
