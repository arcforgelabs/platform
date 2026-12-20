# Arc Forge OpenClaw 2026.12.16-arcforge.2 for Ubuntu WSL2 on Windows

Installed locally on 20 December 2026. No remote Gateway code, permissions or plugin configuration changed. No publication or push. The separate native Linux release stays unchanged.

## Live measurements

Median milliseconds from the AT-SPI activation of Usage or Back until WebKit reported a changed page title. The harness checked the Usage heading and Refresh button or the Chat landmark after each change. This records a route change, not completed painting or the time to download all data. All three windows were open on the same machine, six round trips per Gateway and build. The compiler was idle. Tests used the existing sessions and did not send live chat messages.

| Gateway | Usage .1 | Usage .2 | Back .1 | Back .2 |
|---|---:|---:|---:|---:|
| Primary | 251 | 266.5 | 147.5 | 137.5 |
| Arc | 228.5 | 208.5 | 128.5 | 115 |
| Cato | 251.5 | 193.5 | 155 | 114 |
| All observations | 246.5 | 204 | 142.5 | 124.5 |

The old executable ran from the verified previous installer with its normal renderer and the same workstation launcher logic. The final installed build ran with WSL performance settings and the Windows pointer theme. These are small, sequential samples. NVIDIA utilization sampled after each Gateway varied from 3–9% for .1 and 6–51% for .2. They do not establish causation or predict saturation. An earlier .2 run before the cursor change (release2.tsv) measured 251.5 ms and 120.5 ms overall. An earlier .1 session with compositing disabled (temp1.tsv) measured 254.5 ms and 114 ms. Primary remained the weakest result. Do not assume every route will improve.

## Verification and limitations

- All ten patches replayed against the pinned source. The only differences from the previous source after its nine patches were in four WSL performance files. The WSL launcher was updated separately. The native desktop binary and runtime were unchanged during the final launcher repack. Installed files matched the final package.
- 384 Rust tests passed. Four additional display and privilege tests passed separately. Ubuntu's multicall cat cannot be renamed to bun, so the retention fixture used gnucat in a private mount namespace. Synthetic microphone permissions were tested.
- The packaged inline browser, Quick Chat, Gateway switching and window chrome suites passed. Native browser controls exercised inspection, clicking, typing and tab isolation. A second window suite with the WSL flag exercised resize and window controls. This does not prove that the intermittent external frame lines have disappeared on WSLg.
- Local Browser 0.3.6 passed seven tests. A test Gateway running the packaged Bun runtime performed chat, inspection, handoff and connection isolation with Lossless Claw 1.3.0. Its temporary database contained one conversation and six messages. This was a synthetic model, with the local pilot's existing conversation access setting. Other private remote plugins, real dictation, long-history compaction and actual Windows clipboard transfers were not exercised. Windows picker code is unchanged. Screenshot paste was tested in WebKit with synthetic data.
- Windows keyring recovery, private accessibility bus, launcher and pointer conversion passed. The expected corrupt-keyring negative case logs a PowerShell failure. A GTK/Xvfb test set five cursor types and compared XFixes pixels and hotspots with the generated Xcursor data. The live WSLg processes inherited the app-only cursor theme. Visual parity across displays and busy animation timing are unconfirmed.
