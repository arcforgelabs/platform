"""Compare every Linux desktop build input before accepting public PR evidence."""
import re

_COMPONENT = "components/openclaw-linux-desktop/"
_WORKFLOW = ".github/workflows/openclaw-linux-desktop.yml"
_WORKFLOW_BLOB = "2e98049e7f6b9679cbf75710c37351fe19e03c09"
# A change to the build script may change which files the build reads.
_BUILD_BLOB = "dea9d39e344b8bc2cd301513b62b80972e36dd12"
_FILES = {
    ".gitattributes", "build.sh", "release.json", "openclaw.desktop",
    "desktop-cli-version.patch", "desktop-link-registration.patch",
    "gateway-switch-fixture.patch", "resize-background.patch",
    "webkit-input-admission.patch", "webkit.patch",
}


def _inputs(tree):
    if ".gitattributes" in tree or "components/.gitattributes" in tree:
        return None
    files = {
        path[len(_COMPONENT):]: entry for path, entry in tree.items()
        if path.startswith(_COMPONENT) and entry[0] != "040000"
    }
    # Neither the installer nor the tests read the repository-specific README.
    if files.pop("README.md", ("100644", ""))[0] != "100644":
        return None
    if set(files) != _FILES or files["build.sh"][1] != _BUILD_BLOB:
        return None
    if any(mode != "100644" or not re.fullmatch("[a-f0-9]{40}", sha)
           for mode, sha in files.values()):
        return None
    return files


def matches(local, public):
    """Require the reviewed public workflow and matching Git blobs and modes."""
    if public.get(_WORKFLOW) != ("100644", _WORKFLOW_BLOB):
        return False
    expected = _inputs(local)
    return expected is not None and _inputs(public) == expected
