# Arc Forge OpenClaw for Windows x64

This is a local Windows candidate for the familiar OpenClaw Control UI. The Tauri shell uses WebView2. Gateways own the agents, models, history and server plugins. Windows owns the cursor, file dialogs, screenshots, tray, Quick Chat, dashboard storage and browser input. WebView2 sends input to a specific child view through its own protocol API. It does not open a debugging port. An isolated script world handles inspection and text entry. Each saved gateway has a separate persistent browser directory. Discovered gateways use temporary directories.

## Build

Use a clean Platform checkout on interactive Windows x64 with PowerShell 7.4+, Git, Visual Studio 2022 C++ and Windows SDK, Rust 1.97.1 MSVC, Node 26.13.1, npm 11.20.0, pnpm 12.15.0 and Evergreen WebView2. Set CARGO_HOME and RUSTUP_HOME on the build drive. Run build.ps1 with -BuildRoot pointing at a new directory there. Use a fresh PowerShell process. The script pins the upstream commit and applies webview2.patch directly. It stages the upstream signed Windows Bun runtime and same-commit CLI and runs Rust tests and the interactive WebView2 test. Keep the ZIP and receipt together. The build also creates a per-user NSIS installer. The update signature and Windows Authenticode are separate. Never advertise an unsigned executable as Authenticode signed.

After the Windows pilot and release verification, [approve the Windows ZIP](../../docs/releasing.md#approve-desktop-downloads). This leaves Ubuntu and Windows Companion unchanged.

## Local use

Extract the whole folder to a user-controlled path. Run ArcForgeOpenClaw.exe. Add saved Gateways in the app. On a cold start, pass --open-saved-gateway=NAME for each additional window. A second launch focuses the running instance. No gateway credentials or profile files ship in the package. Windows Credential Manager holds the saved gateway registry. The config is under %LOCALAPPDATA%\au.arcforge.openclaw.windows\state. The embedded browser uses WebView2 data under this product ID. Quit from the tray before replacing the directory. The desktop does not register a default URL handler, run automatic Chrome setup, or install upstream updates over this build.

## Validation and recovery

Run node --test test/*.test.mjs from `extensions/local-browser` in Platform Core. Test navigation, switching and reopening saved gateways, Quick Chat, native dialogs and browser inspection on an isolated fixture. Keep production chats free of synthetic input. Verify the gateway hosting arrangement before retiring any subsystem. Native Ubuntu builds remain separate.

## Windows update release

The built-in Tauri plugin in `arcforge_updates.rs` owns the release URL, feed, six-hour timer and installer checks. Both manual and periodic checks use the same OpenClaw updater. The Windows patch registers the plugin, connects the two hard-coded upstream URLs and checks the selected asset before download. Keep the upstream startup guard, signature verification, download and restart lifecycle intact when updating the pin. No Gateway plugin or credentials are required.

Use the public half of the Arc Forge Tauri key in `windows.pub`. Keep the private key in OpenBao. A missing public key blocks release builds. Never substitute the upstream key. Build with signing credentials absent. Confirm the installer digest in `build.json` before the signing step.

Sign the exact x64 setup executable with the approved Arc Forge signer. Put the Tauri signature next to the installer with an extra `.sig` suffix. Run `node feed.mjs BUILD_DIRECTORY` to verify the installer digest, key ID and signature and write a new `latest-windows.json`. Use a fresh directory for each release. Never reuse an existing version.

After pilot approval, retain the ZIP and receipt per the Platform release guide. Add the matching setup executable and signature to the same desktop tag. Check the hosted bytes before updating the `windows-stable` release feed in arcforgelabs/openclaw. Only promote approved Windows x64 builds. Keep the last approved installer and feed for recovery. If promotion fails, restore the previous feed. Recover a broken launch by quitting the app and manually installing the known-good build with user data retained.

The existing portable pilot needs one manual installer run. Subsequent launches check after three seconds, then every six hours. A staged update waits for Restart to update. Check for Updates also runs a manual check. These actions never restart Cato. Keep the private Linux runtime archive out of public desktop releases.
