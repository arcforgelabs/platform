# Arc Forge OpenClaw for native Ubuntu

[Platform Core](https://github.com/arcforgelabs/platform-core/tree/main/components/openclaw-linux-desktop)
owns the patches and build recipe. Platform stages releases. OpenClaw owns
the base app, build scripts and bundled runtime. The local-browser plugin still ships through ClawHub.
This package adds the Linux WebKit bridge that the plugin talks to.

## Build

Make build changes in Core first. Wait for the [Core Linux build](https://github.com/arcforgelabs/platform-core/actions/workflows/openclaw-linux-desktop.yml)
to pass on `main`. In a clean Platform checkout, run
`python3 -BI scripts/platform-core.py update <full-core-commit>`. Review
the changes between the old and new Core commits alongside the staged
Platform changes. Platform checks the pinned recipe and the public test
results during pull request preflight.

The release workflow runs these commands from a clean Platform checkout
before building. To inspect the same recipe locally, run them at the
repository root.

```sh
python3 -BI scripts/platform-core.py check --ci
python3 -BI scripts/platform-core.py materialize desktop
```

The recipe and patches come from the exact Core commit in
[`platform-core.lock`](../../platform-core.lock). Keep the fetched files
out of private commits.

To stage a release, run [OpenClaw Linux Desktop](../../.github/workflows/openclaw-linux-desktop.yml)
manually from merged `main`. It checks that the upstream tag
still points to the commit in `release.json`, applies the WebKit patches, and uses
OpenClaw's Tauri build to produce the native Ubuntu x64 package. The
`linux-native` package starts the desktop directly and uses Linux dialogs.
The workflow exercises the native inline browser on Ubuntu. Windows has a [separate client](../openclaw-windows-desktop).
The Actions artifact contains the installer, its SHA-256 checksum, and a receipt
with the build track and the Platform, Core and OpenClaw commits. Each installer uses its Arc Forge
revision. The bundled CLI uses the upstream version. If an installed-app
test fails, the workflow keeps a diagnostic artifact for that track.

For a new upstream release, replay the WebKit patches on its tag and refresh
them. Update the tag and full commit in `release.json`. For an
Arc Forge-only fix, update the patch and increment the Arc Forge revision.
Keep a previous release available for recovery.

## Pilot and publish

1. Download the `arcforge-linux-desktop-linux-native` artifact from the intended main commit. Check the track and `platformCommit` in `build.json`. Verify `coreCommit` against that revision’s lock and `upstreamCommit` against the pinned Core recipe’s `release.json`. Run `sha256sum -c SHA256SUMS`.
2. Install on native Ubuntu. Check a saved Gateway after restart, keyring access, chat, inline annotation, click, text entry, screenshot paste, uploads and saving with GTK file dialogs.
3. Stage the exact installer, checksum and build receipt on a draft [Arc Forge release](https://github.com/arcforgelabs/openclaw/releases). Use tag `desktop-v<version>` and identify the OpenClaw base and Arc Forge
   patch in the notes. Use an explicit source tag in the fork and include the
   reviewed patch with the release. Publish only after the pilot passes.
   Download the public asset and verify its SHA-256 against the CI receipt.
4. [Approve the verified Ubuntu installer](../../docs/releasing.md#approve-desktop-downloads).
   The Console follows that channel independently of the staff Chromium build.

## Install and update

On Ubuntu x64, download the `linux-native` installer and use `sudo apt install ./<filename>.deb`.
Start **Arc Forge OpenClaw Desktop** from the app menu and add the remote Gateway in
Connection Settings.

**Check for Updates** opens the Arc Forge release page. To update, download the
newer `.deb` and install it with the same command. Existing saved data remains
in the user profile. The native Windows Companion has its own update path.
