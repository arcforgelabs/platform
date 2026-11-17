# Arc Forge brand assets

Two colours at most in each frame: one background and one ink. A fade uses only lighter and darker tones of the background colour. Palette: dark `#0e1015`, red `#ff5c5c`, white `#fafafa`, light `#f4f4f5`.

## Icons (`icons/`)

The logo mark (A + F) on a rounded tile, the same geometry as `ui/public/favicon.svg`. `arc-forge-icon-sheet.png` shows them all.

| Name | Background | Ink |
|---|---|---|
| `black-flat` | flat black (the current favicon) | white |
| `dark-flat` | flat dark | white |
| `dark-fade` | dark, lighter at the top | white |
| `dark-diagonal` | dark, lighter at the top left | white |
| `dark-spotlight` | dark, lighter behind the mark | white |
| `light-fade` | white to light grey | dark |
| `red-flat` | flat red | dark |
| `red-fade` | red, lighter at the top | dark |
| `red-diagonal` | red, lighter at the top left | dark |
| `red-spotlight` | red, lighter behind the mark | dark |

Each has an SVG (1024) and PNGs at 512, 192, 180 (Apple touch) and 32 px, with transparent corners. **Default: `dark-flat`** (console and sign-in favicon, and the PNG icons in the console manifest). **Optional: `dark-spotlight`.** Keep all the other variants for other uses.

## Square logos (`logos/`)

The same 10 backgrounds as full-bleed squares, with no rounded corners, for profile pictures. The mark sits inside 80% of the circle, so a circle crop never cuts it. Each has an SVG (1024) and PNGs at 1024, 512, 400 and 192 px. `arc-forge-logo-square-sheet.png` shows each square and its circle crop.

**For socials:** `dark-spotlight` or `red-spotlight`, or a fade (`dark-fade`, `red-fade`).

## Link previews (`link-preview/`)

The Open Graph image of arcforge.au: the A and F of the logo start "ARC" and "FORGE", set in Arcforge Petch Bold (`docs/brand/arcforge-petch/`).

- `3a-dark` (the live one), `3b-red` and `3c-light` (black on white).
- Each at 1200×630 (the share size) and 300×157 (the small chat size), plus `arc-forge-link-preview-comparison-sheet.png`.
