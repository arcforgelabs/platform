# Explainer

A small optional skill for in-depth custom HTML explanations.

## Scope

Native session rendering is the main path. The host owns its shell, theme, session messages and action grants. The skill adds connected explanations, evidence disclosure and portable HTML when needed.

The package has no shared reference files. It does not require a theme picker, a chart library or a fixed format. Existing skills do not need to call it.

## Files

- SKILL.md: scope, authoring, native actions, tests and delivery.
- assets/theme.css and assets/theme.js: optional local theme engine.
- scripts/build.py: fragment and standalone packaging.
- examples/session-map.html: host API and short instruction flow.
- examples/flow-balance.html: linked tank cutaway, flow bars and time plot.
- tests/: package and rendered behavior checks.
- proof/: task evidence. Do not install this directory.

## Tests

Use Python 3, Node.js and an installed Playwright module. The tools are not bundled. No package install is needed.

    python3 -m unittest discover -s tests -p "test_*.py" -v
    python3 scripts/build.py examples/session-map.html --out proof/session-map
    python3 scripts/build.py examples/flow-balance.html --out proof/flow-balance
    python3 scripts/build.py examples/icons-and-vendors.html --out proof/icons-and-vendors
    PLAYWRIGHT_MODULE=/absolute/path/to/playwright/index.mjs node --test --test-concurrency=1 tests/theme.test.mjs tests/session.test.mjs tests/flow-balance.test.mjs tests/icons.test.mjs

Choose a new output prefix for each rebuild. The helper refuses to overwrite prior proof. The session test reads proof/session-map.html. Move prior outputs into a dated evidence directory before rebuilding that test input.

The browser checks use an owned local browser. The bridge checks use synthetic host functions. These checks do not prove viewer access or real session prompt delivery.

## Source and promotion

Samuel requested this clean rebuild on 7 November 2026. Arc read the installed visualize skill and the stock show_widget documentation. The visual craft update draws on the original Tools Explainer examples and design guidance. The new example copies no old runtime code. No other skill gained an Explainer dependency.

Platform owns this package at `.agents/skills/explainer`. Edit and review that source before internal installation. Install only the package files, not task proof or caches. Keep production promotion separate from source edits.

## Limits

The build helper checks resource tags and JavaScript syntax. It is not a sanitizer. It does not establish source truth or prevent arbitrary authored JavaScript from accessing the network. Browser checks must inspect runtime requests. Host policy remains authoritative.

OpenClaw supplies the default theme. The optional picker starts with "Use OpenClaw theme". Custom palettes require a user selection.

The local theme engine emits an event for its own changes. CSS-based drawings inherit host tokens directly. A canvas renderer must observe the current host theme and redraw with computed colours.

## Visual craft provenance

Arc inspected arcforgelabs/tools at commit 4c278ce5172fe7ee64c21f44e9bbfcf005064f53. Relevant sources: skills/explainer/references/creative.md, pattern.md, charts.md, and examples/gold/vault.html. Source: https://github.com/arcforgelabs/tools/tree/4c278ce5172fe7ee64c21f44e9bbfcf005064f53/skills/explainer.

The new guidance restores subject-shaped drawings, attached connectors, direct labels, linked views and detail on demand. It does not restore the old kit, mandatory layouts or shared dependencies.
