# Architecture maps

Samuel uses these pages to picture the platform he wants, to see where today's architecture contradicts that picture, and to steer the upgrade. They are a design aid. They do not deploy anything.

Open the built HTML files in a browser. They are self-contained, apart from the font stylesheet.

Samuel's private copies on claude.ai: [vendor landscape](https://claude.ai/artifact/3vAY6QXccVvLqRwuMuM21h), [system map](https://claude.ai/artifact/4cyKa4eGF2pcwEmeMRg6zg) and [vendor security map](https://claude.ai/artifact/LHkkYUyQYTi2PDRXSJQEJD). They are snapshots of the built files, with the cross-links pointed at each other. This folder is the source. After a rebuild that changes a fact, publish both again to the same links.

| Page | What it is for |
|---|---|
| [vendor-landscape/vendor-landscape.html](vendor-landscape/vendor-landscape.html) | Every vendor and tool: what it does, what it holds, its status, and how to leave it. Opens with the provider connection map (every link between providers, with a cost toggle), then Current and Target, three levels of detail, trust and data boundaries, blast radius, the dependency matrix, who holds which key, open questions, what each system costs, and the scaling model (cost as customers grow). |
| [system-map/system-map.html](system-map/system-map.html) | What Arc Forge runs, from five systems down to the functions inside them, and which product does each job. The same picture as an outline. |
| [ssh-key-flow/ssh-key-flow.html](ssh-key-flow/ssh-key-flow.html) | Today and target: desktop signing, gateway deploy keys, OpenBao, host access, and the re-mint order. Names only; no host checks. |
| [vendor-security/vendor-security.html](vendor-security/vendor-security.html) | Vendor security map: secrets by tier (Tier 0 security roots first), the trust and recovery chain, admin accounts per vendor, and YubiKey hold points. Planned and proposed parts are dashed. Built from `vendor-security/src/` with the explainer skill's kit (see the note at the top of that file); `build.js` does not rebuild it. |
| [Deployment map](https://claude.ai/artifact/FhRiAKQcarZ9G5XvMGJdCn) (claude.ai) | Every deployment, with its code tool and vendor, its hardware vendor, and the repository path that holds its code. Owned by the staff Keycloak work (platform#182); not a copy in this folder. |
| [supply-chain-dependency-map.html](supply-chain-dependency-map.html) | Linked explainer: from a known-vulnerability alert to a fix. The vendor map links here from the full inventory. |
| [scanner-need-assessment.html](scanner-need-assessment.html) | Linked explainer: whether a vulnerability scanner is needed, and which one. Linked from the same inventory. |

The two maps read one shared data set. The two explainers are committed as built pages so those links open. This folder's rebuild command does not regenerate them.

## Views

**Vendor landscape.** Switch Current and Target, and Level 1, 2 or 3. Level 1 is the main product in each layer. Level 2 adds the supporting tools. Level 3 is the full inventory, retired vendors included. Products is the default grouping, by the job a tool does. Providers groups the same tools by company, with jurisdiction, ownership, how we pay, the account and the way out. A dashed box with a question mark is a Target slot: a decision that is still open. Sections on the page cover platform shapes, the per-customer build, who touches which system (systems, journeys, trust zones or kinds of data), status, trust and data, blast radius, the full table, the dependency matrix, who holds which key, open questions, and logo attributions. The trust heatmap counts who stores each kind of data and who only passes it through, and splits stores by whether the place of rest is recorded.

**System map.** Level 1 is systems and the people and agents around them. Level 2 is the services inside each system. Level 3 is the functions each service performs. Current shows what runs today. Target adds the planned parts and hides what is being retired. Double-click a system or service to zoom in. A solid box is live. A dashed box is planned, testing or still open.

**Who holds which key** is section 10 of the vendor landscape. It is Ark's content spec: one row per class of secret, ranked by how far a leak would reach, and which holder issues it, holds it, guards it, or is only planned.

## How the pages link

The built files stay in sibling folders.

- From the vendor landscape, a product links to `../system-map/system-map.html#product=<id>`, and the page links to `#level=1` and `#level=3`.
- From the system map, a product links to `../vendor-landscape/vendor-landscape.html#vendor=<id>`.
- The system map also reads `#function=<id>`, `#focus=<id>`, `#level=` and `#mode=current` or `#mode=target`.
- Both maps link to `../supply-chain-dependency-map.html` and `../scanner-need-assessment.html`.

Those paths are written for the built HTML, which sits next to each page's `src/` folder. Open the built HTML file.

## How to edit the data

Shared modules in `shared/` are the single source for both maps. Edit them, then rebuild. Do not edit the built HTML: the next build overwrites it.

| What you are changing | Where it lives |
|---|---|
| A vendor or product (name, provider, status, definition, cost, what it holds) | `shared/vendors.js`, the `window.VL_V` list. One object per product. `id` is the stable id. `n` is the name. `co` is the provider. `st` is `live`, `testing`, `planned` or `retired`. `cat` is the layer. `d` is the definition. `src` is the source key. |
| A source for a fact | `shared/vendors.js`, the `window.VL_S` object. Each key is a short name and a two-item list: the source's name, then a link or an empty string. |
| A system, service, function, journey, trust zone or data kind | `shared/sysgraph.js`, `window.AF_SYS`. `systems` are the five system nodes on the context ring. A product does not become one of those nodes; `sys` on the product says which of them it links to (`2` core, `1` touches). `parts` are the services (`sys` says which system). `fns` are the functions (`part` says which service). `journeys` are ordered steps. `p` lists product ids from `VL_V`. `st` is the status. `only: 'current'` or `only: 'target'` limits an item to one mode. |
| Where a product is allowed to appear | `scope` on the product. `customer` means it was chosen for apps the customer runs, such as Field and Flow, and it stays off the platform rings, the trust counts and the dependency matrix. The table, the status heatmap and the Field and Flow shape still list it. Auth0 is `retired` and ruled out, so it is not an active product. |
| An unknown or a Genuine gap on the system map | On that system, service, function, edge or journey step, set `q` to the question. Use `gap: true` and start `q` with `Genuine gap` when no options have been discussed. Do not invent options. A journey step that is not a function id yet is an object: `{ t, q }` and, when a product is known, `p`. |
| A Target `?` slot on the vendor landscape | `vendor-landscape/src/vendor-landscape.src.html`. The `SLOT` object holds the wording. The `ZONES` target rows place it with `slot:<id>`, for example `slot:unseal`. |
| Pop-up fact lines shared by both maps | `shared/sysfacts.js`. It fills `window.EX` from the graph. `shared/pop.js` places the pop-up and turns `Name [address]` into a link. |
| Logos | Official files in `vendor-landscape/logos/`. `shared/logos.js` embeds them as `window.VL_LOGOS` and records `window.VL_LOGO_SRC` (where the mark came from). A tool with no mark of its own uses the parent project’s mark or its site icon, and the logo note says so. Do not draw a made-up mark. A rejected tool can show its mark in section 12 and stay off the landscape. |
| Money: what each vendor is paid, the provider connection map, the cost toggle and the scaling model | `vendor-landscape/src/money.js`. `COST` is one line per paid vendor (A$ a month, kind, status, plan, sources, `guess: true` for an estimate). `NODES` and `LINKS` draw the hero. `SCALE` and `BOX` hold the unit prices and the guessed usage per customer; `FX` is the exchange rate assumption. Every price names a `VL_S` key; the `p.*` keys are the vendor pricing pages. |
| The board, list and table of every vendor (section 08): views, filters, sort, group-by columns | `vendor-landscape/src/vendor-landscape.src.html`, the `08 every vendor` block. `GROUPS` lists the group-by columns, `FILTERS` the filter selects, `COLS` the table columns, and `label(v, k)` turns a vendor field into the text a column shows and the group it falls in. Add a column to all three. |
| Who holds which key | `specs/key-holder-view.json` is the spec. Copy that object into `vendor-landscape/src/keyholder.js` as `window.VL_KH`. `specs/key-holder-view.md` is the same spec for reading. `specs/build_key_holder_spec.py` regenerates the JSON and the markdown beside itself. |

`shared/sysfacts.js` throws if a fact names a source key that `VL_S` does not have. That is intentional.

## Rebuild

From the repository root:

```sh
node docs/architecture/maps/build.js
```

That writes `vendor-landscape/vendor-landscape.html`, `system-map/system-map.html` and `ssh-key-flow/ssh-key-flow.html`. Commit each changed page with its source.

The key-flow source is `ssh-key-flow/src/ssh-key-flow.src.html`. It uses the existing kit and embeds four product marks from `vendor-landscape/logos/`.

To fail when a committed file would change:

```sh
node docs/architecture/maps/build.js --check
```

The build also fails when `keyholder.js` and `specs/key-holder-view.json` are not the same object.

The build needs Node only. It does not install packages. It inlines `kit/` (the explainer kit these pages were drawn with: `tokens.css`, `explainer.css`, `themes.js`, `charts.js`, `draw.js`, `canvas.js`, `explainer.js`), `shared/`, the key-holder and money scripts, and the small drawing libraries under `vendor-landscape/src/lib/`.

`kit/canvas.js` is ours, not a copy of the explainer kit: it adds an Expand button to every figure that holds a vector graphic and opens it on a full-window canvas (hand tool, select tool with shift-click and box select, zoom buttons, wheel and pinch, pop-ups kept). It reads tokens only, so it can be lifted into the explainer kit unchanged. Mark a figure `data-canvas="off"` to skip it, or `data-canvas` to include a figure that is not an `.ex-figure`.

## The kit check

The kit check is the explainer headless check, vendored as `check.js`. It needs Playwright and a browser. It opens every part, in every theme, in light and dark, at 390px and 1280px, so it is slow on these two pages.

```sh
cd docs/architecture/maps
npm install
CHROMIUM_PATH=/usr/bin/google-chrome node check.js vendor-landscape/vendor-landscape.html
CHROMIUM_PATH=/usr/bin/google-chrome node check.js system-map/system-map.html
CHROMIUM_PATH=/usr/bin/google-chrome node check.js ssh-key-flow/ssh-key-flow.html
```

`npm install` writes `node_modules/` in this folder. Do not commit it.

Continuous integration runs `node docs/architecture/maps/build.js --check` only. It does not run the kit check: that check needs a browser download and a long pass over every part.

## Rules

- Official marks only. If a tool publishes no mark of its own, use the parent project’s mark or its site icon, and say so. Do not draw a made-up mark.
- No placeholder facts. An unknown is `?` with the options, or `Genuine gap` when no options have been discussed.
- Full words rather than acronyms.
- Every fact names a source in `VL_S`.
- No secrets, no IP addresses, no key fingerprints, no private keys, and no customer names.
