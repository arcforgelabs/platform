# Icon sources

## Object icons

The 32 line icons come from the former Arc Forge Explainer's ExDraw.icons map. Each uses a 24 × 24 grid. The new package retains the path data, not the old runtime.

Retained source: [Tools icon map](https://github.com/arcforgelabs/tools/blob/4c278ce5172fe7ee64c21f44e9bbfcf005064f53/skills/explainer/kit/draw.js). These are existing internal assets. This restoration does not establish a separate third-party licence or author for each path. Check provenance before public redistribution.

## Vendor marks

The full retained catalogue has 83 vendor and product entries. Google adds one entry from the earlier small cache.
The catalogue is assets/vendors/index.json. Files are in vendors/library/, with Google in vendors/google.svg.
Each entry retains its source notes, media type, hash and byte count. Source metadata stays as recorded; it is not a fresh licence review.

The retained source is arcforgelabs/platform, commit d85df2b1b750aad5b0f4f3761602e194fa209820, docs/architecture/maps/shared/logos.js.
All 83 decoded images and their source metadata match that registry. The original registry hash is in index.json.
Some entries share a parent mark. Retain those mappings rather than inventing distinct logos.

Sources include Simple Icons 16.35.0, vendor sites, project repositories and site icons. Check each entry's via, src and guide fields.
The earlier six cached marks use Simple Icons 13.21.0. Their manifest and licence remain for compatibility.
Simple Icons uses CC0. That licence does not cover every vendor or project asset in the retained set.
Vendor marks remain trademarks. Preserve per-entry notices and check applicable brand rules before public redistribution.
The presence of an entry does not mean the supplier is active, recommended or approved. Historical vendor marks remain available for historical artifacts.

For a missing vendor, retrieve its exact mark from a pinned catalogue or an official vendor kit. Preserve its source and notices.
Do not fetch a whole upstream catalogue merely to replace this retained collection. Do not fabricate a missing mark.

## Embed

Use inline SVG for line icons. It inherits currentColor from the host theme.
Use a data URI for vendor SVGs. Keep a light neutral plate for black marks in dark themes.
Embed only the selected assets. The final explanation must not need an icon CDN.

The icon example is a source sample. The host owns its theme and shell. A static logo is not a control.
