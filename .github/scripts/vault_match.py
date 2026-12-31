"""Allow Core's local-vault test only for the reviewed Bitwarden installation."""

# Platform 71a1ca6b / Core ac4f188c: identical OpenClaw and CLI versions,
# Vaultwarden image, source list and pack commands. Only the defaults source
# and temporary directory differ. Review both harnesses before changing pins.
ROLE = "ansible/roles/openclaw-gateway/"
E2E = "extensions/bitwarden/e2e/"
PRIVATE = {
    ROLE + "defaults/main.yml": ("100644", "363c03dd44b664739f395400f2f9b34c246fa905"),
    ROLE + "tasks/bitwarden.yml": ("100644", "819b566c1a4a75c07ec80815ed2fb3762aba9837"),
    E2E + "run.sh": ("100755", "e37321eebc3bdc89b1a53017c88dc669f38642d6"),
}
PUBLIC = {
    E2E + "versions.yml": ("100644", "dbaa214240e45dd2fed67769b964423b952a89b7"),
    E2E + "run.sh": ("100644", "a9898c98be02db163dde60eaabd881ca53bcfc96"),
}


def matches(private, public, owned, plugins, groups):
    # The plugin matcher has checked the complete package, including modes
    # and every shared file. The npm job alone cannot prove the browser flow.
    return ("bitwarden" in plugins and "Autofill with a local test vault" in groups
            and E2E + "run.mjs" in owned
            and all(private.get(p) == entry for p, entry in PRIVATE.items())
            and all(public.get(p) == entry for p, entry in PUBLIC.items()))
