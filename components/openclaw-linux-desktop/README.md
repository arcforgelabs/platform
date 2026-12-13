# Arc Forge OpenClaw for Ubuntu and WSL

Platform owns the release recipe. OpenClaw owns the base app, build scripts,
and bundled runtime. The local-browser plugin still ships through ClawHub.
This package adds the Linux WebKit bridge that the plugin talks to.

## Build

[OpenClaw Linux Desktop](../../.github/workflows/openclaw-linux-desktop.yml)
builds a candidate for a pull request that changes this component. Run it
manually from merged `main` to stage a release. It checks that the upstream tag
still points to the commit in `release.json`, applies the WebKit patches, and uses
OpenClaw's Tauri build to produce two Ubuntu x64 packages. The
`linux-native` package starts the desktop directly and uses Linux dialogs.
The `wsl` package includes the WSL launcher and uses Windows file dialogs
when Windows interoperability is available. Both packages upgrade the same
desktop application and use the same Gateway and app data formats. The
workflow installs and runs OpenClaw's native inline browser test on each
package in its own runner.
The Actions artifact contains the installer, its SHA-256 checksum, and a receipt
with the build track and both source commits. Each installer uses its Arc Forge
revision. The bundled CLI uses the upstream version. If an installed-app
test fails, the workflow keeps a diagnostic artifact for that track.

For a new upstream release, replay the WebKit patches on its tag and refresh
them. Update the tag and full commit in `release.json`. For an
Arc Forge-only fix, update the patch and increment the Arc Forge revision.
Keep a previous release available for recovery.

## Pilot and publish

1. Download the `arcforge-linux-desktop-linux-native` and
   `arcforge-linux-desktop-wsl` artifacts from the intended `main` commit.
   Verify each track and commit in its `build.json` and run
   `sha256sum -c SHA256SUMS` in each artifact directory.
2. Install the WSL build on a clean profile and on the existing WSL pilot
   profile. Also install the native build on Ubuntu. Connect to the intended Gateway, get a fresh reply,
   quit and reopen, and confirm there is no keyring dialog. With the
   ClawHub plugin installed, test an inline annotation, click, and text
   entry in the same visible tab. The CI test uses a local fixture and
   cannot cover Windows keyring, file dialogs, or live Gateway behavior.
   Check the file-dialog flows below on Windows and one upload and save on native Ubuntu.
3. Put both exact installers, their checksums, and their build receipts on a draft GitHub
   release. Use track-specific names for the checksum and receipt assets
   so both can be attached to the same release in [the Arc Forge OpenClaw fork](https://github.com/arcforgelabs/openclaw/releases).
   Use tag `desktop-v<version>` and identify the OpenClaw base and Arc Forge
   patch in the notes. Use an explicit source tag in the fork and include the
   reviewed patch with the release. Publish only after the pilot passes.
   Download the public asset and verify its SHA-256 against the CI receipt.
4. Update the version in `ui/src/lib/downloads.ts` to point **Connect a
   computer** to the two published installers. Deploy the Platform change
   through the normal Platform route.

## Install and update

On Ubuntu x64, download the `linux-native` installer and use `sudo apt install ./<filename>.deb`.
Start **Arc Forge OpenClaw Desktop** from the app menu and add the remote Gateway in
Connection Settings.

On Windows, download the `wsl` installer and install it from the Ubuntu WSL terminal
with `sudo apt install /mnt/c/Users/<you>/Downloads/<filename>.deb`. Start the
remote profile with `openclaw-arcforge-wsl --gateway <address-from-platform>`.
Then use **Arc Forge OpenClaw Desktop (Ubuntu)** from Start to reopen that profile. Use the
same Ubuntu and Windows user accounts on later launches. The launcher
keeps its keyring encrypted and uses Windows user protection to unlock it.
Run `openclaw-arcforge-wsl --self-test` for an isolated unlock and reopen check.

Linux Desktop Browser 0.3.6 is installed and enabled on compatible Arc Forge
cloud Gateways by default. When using a separately managed Gateway, install
[Linux Desktop Browser 0.3.6 from ClawHub](https://clawhub.ai/arcforgelabs/openclaw-robo-local-browser)
on that Gateway and allow `local_browser` in the intended agent’s tool policy.
Both desktop installers use the plugin on the connected Gateway.

The WSL launcher starts standard Linux accessibility (AT-SPI) before OpenClaw.
It shares the accessibility socket with assistive tools running as the same
Ubuntu user through the app's `AT_SPI_BUS_ADDRESS` environment variable.
The socket sits in a private runtime directory and is removed when OpenClaw
quits. OpenClaw still opens if accessibility cannot start.

In WSL, enable Windows interoperability for the Ubuntu distribution. The
native dialog opens on Windows and passes only the selected paths back to
WebKit. Select locations that Ubuntu can access, such as Windows Downloads.
**Ctrl+V** in chat still accepts screenshots from the Windows clipboard.

## File dialog audit

| Entry points | WSL dialog and pilot checks |
| --- | --- |
| Profile and onboarding avatars, agent avatars, appearance background | Open a single Windows image, verify the PNG/JPEG/WebP filter where the control specifies it, and cancel without replacing the existing image. |
| Chat File, Media and Camera attachments, including the new-session composer | Open one or several Windows files according to the input. Check the media filter and a single image for Camera on desktop WebKit. Also check text paste and a fresh Windows screenshot. |
| Skills and agent template uploads, terminal attachments, chat resource requests | Select the accepted file type, including `.tgz` for agent templates. Check a folder upload with a nested file in both Skills and chat resources. |
| Uploads in an embedded WebKit browser tab or hosted frame | Select files from that view and verify a navigation or close during selection discards the pending selection. |
| Save browser asset | Use the Windows Save dialog with the suggested filename. Check cancel, a filename with spaces or Unicode, and the overwrite prompt. The browser's normal automatic downloads use their existing flow. |

Both installers use the same Debian package name. To switch tracks at the
same version, use `sudo apt install --reinstall ./<track-package>.deb`.

**Check for Updates** opens the Arc Forge release page. To update, download the
newer `.deb` and install it with the same command. Existing saved data remains
in the user profile. The native Windows Companion has its own update path.
