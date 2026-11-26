# Handover: console redesign (Blacksmith structure)

Status: 18 Nov 2026. Written by the Claude thread "Study Blacksmith console coming-soon patterns" for the Arc session that takes this work next. Read the root `AGENTS.md` and [README.md](README.md) of this folder first. This page gives the state of one topic only.

## 1. Goal

Samuel likes the Blacksmith console (app.blacksmith.sh): its structure, layout, sidebar function, graphics and clarity. The Arc Forge console (`ui/`) moves toward that structure. Samuel said on 17 Nov 2026: keep **only** the raised inset main panel (rounded corners, a slight shadow, and its type). Everything else can change.

## 2. What is live

| PR | Merged | What it does | Deploy |
|---|---|---|---|
| #1504 | 4dd8094 | Word mark as SVG outlines from the link-preview artwork (`ui/src/components/arc-forge-wordmark.tsx`, built by the study's `wordmark-drafts/build.py`). The rail shows the same AF, same size and place. | #1507, applied at bddf9f3 |
| #1510 | 7ba9634 | The redesign. See the list below. | #1512, applied at 7ba9634 |

#1510 contains:

- **Home** at `/` (`ui/src/features/home/`): a greeting; one accent card that opens the first online agent; live numbers (agents online, AI used this month with a dashed meter); tiles for Backups, Reports and Support with pixel glyphs. On a phone, the live numbers come directly after the accent card.
- **Agents** moved to `/agents`. The **poster card** (`ui/src/features/claws/claw-card.tsx`): a pixel icon made from the agent's name (`ui/src/components/pixel-icon.tsx`) on an accent band, the status tag, a dashed live strip, the name, address, version and last backup. Then the **Open** pill (dark, accent text, OpenClaw lobster from `ui/src/components/openclaw-mark.tsx`) and a "⋯" menu with **View backups**. Above the cards: All / Online / Offline filter chips with counts.
- **Sidebar**: no group headings; Team, Usage and Settings at the foot (Usage and Billing pages sit in the Settings sidebar); the account menu under the word mark (`org-switcher.tsx`; `nav-user.tsx` is gone); the "Agents online" live box at the foot (`sidebar-live.tsx`).
- **Second sidebar** (`section-sidebar.tsx`, data in `layout/data/sidebar-data.ts` `sections`): Usage and billing (Usage, Billing) and Settings (Sign-in and security, Appearance). On a phone it is tabs at the top of the page. When it shows, the collapse button sits in its head and a click on the word mark collapses the sidebar.
- **Backups** accepts `?agent=<name>` and shows that agent only, with a link back to all agents.
- **Accent**: OpenClaw website orange. Dark #EB724E with dark text #160d09; light #BD4A27 with white text. It is in `ui/src/styles/arcforge-accent.css`. Never edit the upstream theme files in `ui/public/themes`.
- **Number font**: Arcforge Petch Medium (our own face, OFL) for every live number, as Tailwind `font-number`. Tiny5 and Geist Pixel are removed.
- The command menu (Ctrl+K) lists the section pages too.

Other threads changed the same files after #1510: #1518 (Update OpenClaw on a box, adds to the agent card) and #1522 (import an agent from a backup). Read `git log -- ui/src` before you change the card.

## 3. Waiting on Samuel

1. **Visual checks of Deploys #1507 and #1512.** Both applied and their second plans are empty. The live console redirects to sign-in in Haven's managed browser. Samuel signs in to the `console-1507` tab, then an agent checks: Home, Agents cards and menu, the second sidebar and collapse, `/backups?agent=…`, dark and light. Record the result on #1512 and #1507, then close them. Do not repeat a deployment.
2. **This handover PR**: the agent merges it when CI is green.

## 4. Samuel's decisions (17 Nov 2026)

- No artifact or mock pages for the redesign. Drafts are screenshots of the real console code in demo mode. No PR until he approves a draft.
- Word mark 32 px tall (`h-8`) in both states; light and dark only; the mark uses `currentColor`.
- Export is not a button on the agent card. The card menu goes to View backups; export stays on the Backups page.
- The card Open button is the same dark pill as the Home card's Open button.
- Card layout: he picked **card 3 (poster)**. **Card 2 (row)** is held in reserve as the alternative for the **list view**. Its code is `RowCard` in `/mnt/project-files/blacksmith-study/reserve/claw-card-drafts.tsx` (project files; shots `redesign/card2-*.png`).
- Number font: Arcforge Petch Medium. He rejected Tiny5 (too pixelated) and Pixelify Sans (digits hard to read).

## 5. Next steps (not started)

In a likely order. Each one: draft as screenshots first, then a draft PR after Samuel's yes.

1. List view: replace `claw-table.tsx` with the reserved row card (card 2), if Samuel still wants it.
2. Sidebar open and close animation: 240 ms, `cubic-bezier(.22,1,.36,1)`; tooltip at 0 ms, right side, 4 px, no arrow (measured in the study).
3. Coming-soon shell and an inline "Soon" tag, for pages that are not built (Apps, and plans that are not on sale). "Notify me" adds the person to our mailing list. It may stay inactive until SendGrid is live, but the list, form fields and config must be in place.
4. Appearance: Blacksmith-style depth sliders (0 to 100, step 5) in Settings, Appearance.
5. Home: more live tiles when their data exists (for example reports due, last restore).
6. OpenClaw profile picture: each box reports the agent picture set in OpenClaw (the Gateway serves it at `/avatar/<agentId>` behind operator auth, so the browser cannot read it directly). Then turn on the "OpenClaw picture" option in Settings, Appearance, and show it in place of the generic agent icon on each card.
7. Later, not a priority (Samuel, 24 Nov 2026): the agent's Lobsterdex walks along a thin strip above the dashed status line of its card, as the OpenClaw UI does.

## 6. How to work on it

- Demo server: `cd ui && VITE_DEMO=1 pnpm dev --host 127.0.0.1 --port 5173 --strictPort` (stop an old copy first). Theme for screenshots: localStorage `platform.console.theme.v1` = `{"theme":"knot","themeMode":"dark"}`.
- Checks before a push: `pnpm exec tsc -b`, `pnpm exec eslint src`, `pnpm exec prettier --check src`, UI tests `CHROMIUM_PATH=<chromium> pnpm test:ui`, worker tests `pnpm exec vitest run --project worker`, and the demo e2e `pnpm test:demo-state` and `pnpm test:demo-reports`.
- The sign-in e2e (`ui/e2e/keycloak.ts` `expectConsole`) expects the Home greeting after sign-in. The demo-state e2e reaches Billing through the Usage button. Change them if the landing page or the nav changes.
- `tofu/console/bundle` is a committed build of `ui/`: run `scripts/console/check-bundle.sh --write`, then the same script without `--write`.
- A merge never deploys. A console journal holds `tofu-plan-console <sha>`, then `1118 tofu-apply-console <sha> <add> <change>`; add `1166 console-migrate <sha>` first only when `ui/worker/migrations` changed. Samuel's instruction that names the console is the order; the YubiKey approval is the only stop.

## 7. Where things are

- Study page (patterns, measurements): https://claude.ai/artifact/MieDo2eMz8z5P1XALg5n65
- Console map page: https://claude.ai/artifact/RK4YCAVzSxtTcoPhNsn4Kr
- Project files `/mnt/project-files/blacksmith-study/`: `shots/` (Blacksmith screenshots; one holds billing details, never copy them), `redesign/` (every draft screenshot), `reserve/` (card drafts), `wordmark-drafts/`, `arc-handoff.md` and `study-handoff.md`. The Arc tour report is on the workstation at `~/repos/artifacts/blacksmith-study/arc-report.md`.
- Brand fonts: `docs/brand/arcforge-petch/`; web copies in `ui/public/fonts/`.
