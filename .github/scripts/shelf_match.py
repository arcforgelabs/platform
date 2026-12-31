"""Pinned projection of the public tool shelf installation and identity tests."""


def matches(local, public):
    """Real paths still get a private install and all private ShelfList checks.

    Reviewed fixture differs only in source and destination names for ordinary
    tools. The task files match byte for byte. Host, ToolShelf and ShelfIdentity
    have identical syntax trees. Refresh both defaults and test pins together
    only after reviewing names, tool ordering, modes and link handling.
    """
    root = "components/tool-shelf/"
    role = "ansible/roles/gateway-runner/"
    if public.get(".github/workflows/tool-shelf.yml") != (
            "100644", "639d7ab3540c3e5a43164b2093287546b701d2f9"):
        return False
    pins = {
        # The public versions file includes only the matching Ansible core pin.
        "versions.yaml": ("d673493f255a301406a878bd2e2b31ddf4e21c25", "8e20feb777e78028f870ff1848268b25ef514202"),
        role + "defaults/main.yml": ("8ef1f3875e0c2f9d71258ee66d81f2ce4d75f24f", "e4b30905ae8b2f841e8cae95fe667c79aa5ed538"),
        role + "tests/test-tool-shelf.py": ("c1d26f5269aa42c4e15bf4302c7c7268847411a7", "ba7e428b2c11914e1072ed9a35d8352ea1bc64c1"),
        role + "tasks/name-shelf.yml": ("4084a3af5ef63c37cca89258763cbe31d914324c",) * 2,
        role + "tasks/shelf.yml": ("62e678f177ad33cced5807869d7fd7b7f1d6e27f",) * 2,
        # Both jobs pass this script to python3, so the public mode is sufficient.
        "scripts/install-ansible": ("ada8734002cdc35d7e93386187f84abc7c55c996",) * 2,
    }
    for path, (source, projected) in pins.items():
        mode = "100755" if path == "scripts/install-ansible" else "100644"
        if local.get(path) != (mode, source) or public.get(root + path) != ("100644", projected):
            return False
    return True
