**Retired desktop track.** Keep the pinned recipe for rollback and the shared patch series for reproducible builds. Rebuild only by manual dispatch. Use the [Windows client](../openclaw-windows-desktop) on Windows and [native Ubuntu](../openclaw-linux-desktop) on Linux. A Gateway running in WSL is independent of this desktop.

# Arc Forge OpenClaw for Windows via Ubuntu WSL2

This release targets amd64 Ubuntu under WSL2 with WSLg and Windows interoperability. The recipe accepts only the wsl track. The package name and app ID stay compatible with previous installations. The installer filename, launcher label and Debian description identify WSL. Keep the general Linux track on its separate release recipe.

## Build and test

From a clean Platform checkout with these changes committed, run the included workflow in a disposable build runner. The script installs the package on its runner. The workflow pins the upstream tag and commit in release.json, applies all ten patches and builds a WSL desktop with Tauri. This archive records a local build using the identical verified runtime payload from arcforge.1. The workflow itself has not been dispatched. The native Linux release was not changed.

## Behavior

The WSL compile flag and WSL_DISTRO_NAME gate the rendering changes. Default to disabling DMA-BUF unless explicitly forced or overridden. WebKit compositing remains available. Reduce grid transitions and menu blur on trusted dashboard pages, collapse duplicate resize and history notifications and suppress GTK decoration shadows on custom-framed windows. The window controls and native browser remain separate. Server data, authorization and route caching stay with the Gateway. The upstream dashboard already warms routes on hover.

The WSL launcher imports 32-pixel Aero cursors from the local Windows installation into its private cache. No Windows cursor files are distributed. The WSL profile launcher on this workstation uses the same helper. Monochrome inversion becomes dark ink under Xcursor. Other cursor schemes, high-DPI scaling and pointers specified by web content can differ. Set ARCFORGE_WSL_SYSTEM_CURSOR=1 before launching to opt out. ARCFORGE_WSL_STOCK_RENDERING=1 disables the rendering changes. Quit the app fully between tests.

## Verification

Test the saved profiles, Windows keyring, AT-SPI socket, browser controls, file dialogs, screenshot paste, Quick Chat, and the Start shortcut. Run the browser plugin and memory plugin against an isolated test Gateway. Avoid sending test messages to live workspaces. Keep the previous installer and private profiles outside the build archive.

Build from the openclaw-wsl-desktop workflow. The independent native Linux release stays pinned in ../openclaw-linux-desktop. See [the workstation verification](verification.md).
