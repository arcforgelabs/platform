# Arc Forge OpenClaw for Ubuntu and WSL

Platform owns the release recipe. OpenClaw owns the base app, build scripts,
and bundled runtime. The local-browser plugin still ships through ClawHub.
This package adds the Linux WebKit bridge that the plugin talks to.

## Build

[OpenClaw Linux Desktop](../../.github/workflows/openclaw-linux-desktop.yml)
builds a candidate for a pull request that changes this component. Run it
manually from merged `main` to stage a release. It checks that the upstream tag
still points to the commit in `release.json`, applies the WebKit patches, and uses
OpenClaw's Tauri build to produce an Ubuntu x64 `.deb`. It installs that package
on the runner and runs OpenClaw's native inline browser test on the installed app.
The Actions artifact contains the installer, its SHA-256 checksum, and a receipt
with the upstream and Platform source commits. The installer uses its Arc Forge
revision, while the bundled CLI keeps the upstream version. If an installed-app
test fails, the diagnostic artifact is named `arcforge-linux-desktop-unqualified`.

For a new upstream release, replay the WebKit patches on its tag and refresh
them. Update the tag and full commit in `release.json`. For an
Arc Forge-only fix, update the patch and increment the Arc Forge revision.
Keep a previous release available for recovery.

## Pilot and publish

1. Download the `arcforge-linux-desktop` artifact from the successful build
   of the intended `main` commit. Verify the commit in `build.json` and run
   `sha256sum -c SHA256SUMS`.
2. Install the same file on a clean Ubuntu WSL profile and on the existing
   pilot profile. Connect to the intended Gateway, get a fresh reply,
   quit and reopen, and confirm there is no keyring dialog. With the
   ClawHub plugin installed, test an inline annotation, click, and text
   entry in the same visible tab. The CI test uses a local fixture and
   cannot cover Windows keyring or live Gateway behavior.
3. Put that exact `.deb`, its checksum and `build.json` on a draft GitHub
   release in [the Arc Forge OpenClaw fork](https://github.com/arcforgelabs/openclaw/releases).
   Use tag `desktop-v<version>` and identify the OpenClaw base and Arc Forge
   patch in the notes. Use an explicit source tag in the fork and include the
   reviewed patch with the release. Publish only after the pilot passes.
   Download the public asset and verify its SHA-256 against the CI receipt.
4. Platform's **Connect a computer** dialog links to the release page. Deploy
   that Platform change through the normal Platform route. The Windows
   Companion and upstream downloads keep their existing links.

## Install and update

On Ubuntu x64, download the `.deb` and use `sudo apt install ./<filename>.deb`.
Start **Arc Forge OpenClaw Desktop** from the app menu and add the remote Gateway in
Connection Settings.

On Windows, download the same file and install it from the Ubuntu WSL terminal
with `sudo apt install /mnt/c/Users/<you>/Downloads/<filename>.deb`. Start the
remote profile with `openclaw-arcforge-wsl --gateway <address-from-platform>`.
Then use **Arc Forge OpenClaw Desktop (Ubuntu)** from Start to reopen that profile. Use the
same Ubuntu and Windows user accounts on later launches. The launcher
keeps its keyring encrypted and uses Windows user protection to unlock it.
Run `openclaw-arcforge-wsl --self-test` for an isolated unlock and reopen check.

The WSL launcher starts standard Linux accessibility (AT-SPI) before OpenClaw.
It shares the accessibility socket with assistive tools running as the same
Ubuntu user through the app's `AT_SPI_BUS_ADDRESS` environment variable.
The socket sits in a private runtime directory and is removed when OpenClaw
quits. OpenClaw still opens if accessibility cannot start.

In the WSL desktop chat, **Ctrl+V** can attach a screenshot from the Windows
clipboard. **Attach → File** and **Attach → Media** open the Windows file picker.
These actions use Windows
interop, which must be enabled for the Ubuntu distribution. Include a fresh
Snipping Tool screenshot and a file selected from Windows Downloads in the
Windows pilot. Also check text paste and picker cancellation.

**Check for Updates** opens the Arc Forge release page. To update, download the
newer `.deb` and install it with the same command. Existing saved data remains
in the user profile. The native Windows Companion has its own update path.
