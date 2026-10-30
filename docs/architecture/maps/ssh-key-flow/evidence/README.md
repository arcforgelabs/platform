# Key-flow page evidence

These screenshots show the built explainer in a browser. The diagrams use reported facts and repository source. They contain no live host data.

- [Desktop](desktop.png): 1280 × 1000 viewport, full page.
- [Phone](phone.png): 390 × 844 viewport, full page; wide figures scroll inside their cards.

The explainer skill check passed in all four themes, light and dark, at 390 and 1280 pixels. Each of the 16 checks opened all 51 parts. The theme menu and the artifact viewer’s style policy passed.

Browser checks passed at 320, 390 and 1280 pixels: all three canvases opened; zoom, selection, definitions and close worked. Keyboard open, close and focus return passed. The page had no horizontal overflow. Its only network requests were for fonts.

The rebuilt vendor map passed a shared canvas check at 390 and 1280 pixels. No host, private key file, agent or vault was read. No key operation or production change was run.

The control check used the same page with the old and new shared canvas code under the artifact viewer’s style policy. Before: all three controls failed at 776 × 781 pixels. After: all three passed at 28 × 28 pixels, with an icon and a hover name. One worker took 1.59 seconds.

Rebuild from the repository root:

```sh
node docs/architecture/maps/build.js --check
```

Run the browser check from `docs/architecture/maps/`, after `npm ci`:

```sh
CHROMIUM_PATH=/usr/bin/google-chrome node check.js ssh-key-flow/ssh-key-flow.html
```

The local run also used the explainer skill’s current `scripts/check`, which checks the icon control under the artifact viewer’s style policy. The checker reports a warning about the kit’s unused `exp` colour; it does not fail the page.
