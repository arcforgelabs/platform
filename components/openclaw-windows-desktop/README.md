# Arc Forge OpenClaw for Windows x64

This is a local Windows candidate for the familiar OpenClaw Control UI. The Tauri shell uses WebView2. Gateways own the agents, models, history and server plugins. Windows owns the cursor, file dialogs, screenshots, tray, Quick Chat, dashboard storage and browser input. The Linux-only patches in the pinned series stay behind their platform gates. WebView2 sends input to a specific child view through its own protocol API. It does not open a debugging port. An isolated script world handles inspection and text entry. Each saved gateway has a separate persistent browser directory. Discovered gateways use temporary directories.

## Build

Use a clean Platform checkout on interactive Windows x64 with PowerShell 7.4+, Git, Visual Studio 2022 C++ and Windows SDK, Rust 1.97.1 MSVC, Node 26.13.1, npm 11.20.0, pnpm 12.15.0 and Evergreen WebView2. Set CARGO_HOME and RUSTUP_HOME on the build drive. Run build.ps1 with -BuildRoot pointing at a new directory there. Use a fresh PowerShell process. The script pins the upstream commit and applies the archived patch stack followed by webview2.patch. It stages the upstream signed Windows Bun runtime and same-commit CLI and runs Rust tests and the interactive WebView2 test. Keep the ZIP and receipt together. The desktop executable is unsigned. Do not publish this local test package as a signed installer.

## Local use

Extract the whole folder to a user-controlled path. Run ArcForgeOpenClaw.exe. Add saved Gateways in the app. On a cold start, pass --open-saved-gateway=NAME for each additional window. A second launch focuses the running instance. No gateway credentials or profile files ship in the package. Windows Credential Manager holds the saved gateway registry. The config is under %LOCALAPPDATA%\au.arcforge.openclaw.windows\state. The embedded browser uses WebView2 data under this product ID. Quit from the tray before replacing the directory. The desktop does not register a default URL handler, run automatic Chrome setup, or install upstream updates over this build.

## Validation and recovery

Run node --test test/*.test.mjs from extensions/local-browser. Test navigation, switching and reopening saved gateways, Quick Chat, native dialogs and browser inspection on an isolated fixture. Keep production chats free of synthetic input. Verify the gateway hosting arrangement before retiring any subsystem. A local WSL gateway may still provide the loopback endpoint. For a desktop rollback, quit the Windows client and use the retained WSL launcher. No server migration is involved. Native Ubuntu builds remain separate.
