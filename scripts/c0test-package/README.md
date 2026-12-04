# Native package verification

This tool checks the retained public package without text conversion.
It does not extract files, run the helper, fetch a release or change a shelf.

```sh
python3 -B -I scripts/c0test-package/verify.py /path/to/package.tar.gz
python3 -B -I scripts/c0test-package/test-verify.py
```

`pins.json` selects the retained package from the PR #2032 proof.
The source closure matches merged commit `8e8feb9cba9c36474af2363c365ecbfa5f5cc6b4`.
The archive and all five members use SHA-256 over their exact bytes.
The manifest, file inventory, sizes, modes and checksum list must agree.
The checker retains one byte buffer for authentication and archive parsing.
The command has no pin override.

The archive URL remains `null` because no release asset was selected.
The pins record a retained artifact, not a released or installed tool.
Do not pass ELF bytes through Ansible text lookup to name a shelf.
Use the checked binary digests for that later integration.

`VERIFIED_PACKAGE_ONLY` grants no installation or reset authority.
U0 custody, U2 input/state correspondence and the full integration test remain separate.
Actual-plan review and hardware consent also remain separate.
No change to the native parser or its source closure occurs here.
