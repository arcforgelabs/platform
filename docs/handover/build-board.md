# Build board handover

Status: handover, 18 November 2026, 00:20 UTC (git ownership added 00:20 UTC). For the next session that keeps the Platform build board current: an Arc session in OpenClaw, or a Claude session.

## 1. What the board is

The build board ("Platform build progress") is Samuel's one progress page for the platform. It shows how close V0 is, who holds each next step, and what landed. It is a single HTML page.

- **Git owns the board** (Samuel, 18 November 2026). A private GitHub repo (section 2) is the one source of truth. Every update is a git change: a commit, or a pull request where the repo needs one.
- **Arc** makes the updates (Samuel's choice B). The team server serves only what git holds, behind Cloudflare Access. Never edit the served copy by hand.
- **Arc or Claude can own it, and work can move between them** (Samuel). Both use the same steps: clone the private repo, patch, check, commit. No step needs one of them only. The team server pulls each new commit, so a commit from either one updates the served board.
- A Claude session needs the private repo added to its environment (repository access). Arc needs a GitHub token for that repo only.
- Old link (claude.ai, private to Samuel's account, last version v71): https://claude.ai/artifact/6SYW9TY3qsWQAgiC4tGkd6
- Current board version: **v71** (claude.ai publish Version 81). The board version and the claude.ai version are two different counters. Only the board version shows on the page.
- Samuel reads it on his phone first. He comments on parts of the page.

## 2. Where the source lives

The page source is **not** in this repo. It names private work (customers, other companies, people) and this repo goes public (about 2 December 2026). Keep it out of this repo.

**Home: the private repo `arcforgelabs/artifacts`** (from 20 November 2026, pending its pull request #36):

- The board: `artifacts/6SYW9TY3qsWQAgiC4tGkd6/index.html` (v71, the original export byte for byte, with its local assets `exb-patch.css` and `exb-patch.js`).
- The review and update bundle: `build-progress/`. Its entry point is `build-progress/progress.html`. It holds `README.md` (preview and check commands), `review-items.json` (stable item ids for comments and sessions), and `tools/` (patch and browser-check scripts).

Each new version is one commit: `build board vN: <what changed>`. Never put the board in a public repo.

**Start-up for Arc (once):** make the team server serve `progress.html` from that repo (it pulls the newest commit), behind Cloudflare Access. Set this serving up as code, as other team server changes are. Tell Samuel the new link. Then publish one last version to the old claude.ai link that says where the board moved.

Earlier copies, kept as history:

| What | Where |
|---|---|
| Current page | Claude project files: `build-progress/current/progress.html` (same as `progress-v71.html`) |
| Patch scripts | `build-progress/current/patch70.py`, `patch71.py` |
| Chart fragments | `doors70.js`, `who70.js`, `stops70.js`, `deps70.js`, `facts70.js` |
| Check scripts | `shotall.js`, `shot2.js`, `errs.js`, `shotsec.js`, `shotsrc.js` (Playwright) |
| Older versions | `build-progress/2026-11-17-v56/` (v56 to v70) |

If you cannot reach the project files, open the board link and save the page. The saved HTML is the full source.

## 3. How to update it

Do not edit by hand in a text editor. Write a small patch script that reads version N and writes version N+1. Copy `patch71.py` as the model.

1. Copy `progress-vN.html`. Make `patchN+1.py` with `rep(old, new)` calls. Each `rep` asserts the old text exists, so a stale patch fails loud.
2. Change these parts, in this order:
   - The `V0` array (search `var V0 = [`): the groups and rows of the finish line. A row is `[key, title, note, [logos], done, total]`. Groups: `arc`/`sam`/`cl` (left for V0), `done`, `ven` (V0.5, not on the path).
   - The red line: it is hard-coded to one row key, near `r[0] === 'v0.tests'` (2 places). Point it at the next step on the path.
   - The stat tiles (`pg-stat` buttons near the top): counts of parts left, done, and so on.
   - The critical path (`i === 12` in 3 places marks the active step).
   - Holds (`var DOORS = [`), Who clears each hold, the road (`var STOPS = [`, `var TODAY = [`), and What waits on what. Each is a fragment you swap whole.
   - The status line (`Status at ... · version N`), the merged pull request count, and the alt text of each changed chart.
3. Add facts at the end: just before the `})();` that closes the last facts script, above the `/* ExCanvas` script. A fact is `E(key, title, label, definition, [lines])`. To keep an old text, use `EX[key].d` or `EX[key].x`. Every `data-ex` key on the page needs a fact.
4. Run the checks (Playwright, Chromium):
   - `node shotall.js $PWD/progress-vN.html $PWD/out dark`. Good result: only 2 `ERR_FILE_NOT_FOUND` errors, `missingEX: []`, `hscroll: false`.
   - `node shot2.js $PWD/progress-vN.html $PWD/out`: no errors on desk and phone.
   - Look at `out/fig-v0-dark.png` before you publish.
5. Commit the new version to the private repo. The team server then serves that commit at the same link. Nothing changes the board outside git.
6. Tell Samuel in one short line: the new version and what changed.

Arc and Claude use these same steps. The check scripts need Node and Playwright with Chromium. The old claude.ai link is not part of the flow. Publish there only if Samuel asks: use the Artifact tool with `url` set to that link, and ignore the publish warning about the `db` capability (a false hit; never declare `db`).

## 4. Style rules (from Samuel, firm)

- ASD-STE100 simple English. Short sentences. No essays: Samuel removed sections that he said were stale or too long.
- Diagrams first. Every part opens a definition (the facts map).
- Arcforge dark design: the explainer kit, tokens only (no literal colours), Geist and JetBrains Mono, red accent.
- Phone width 400 must work, with no side scroll. No tree charts and no card-bars on the phone.
- No deploy numbers in chart labels. Put them in the facts.
- Sources section: raw links kept, but condensed.
- Never print secrets, tokens, approval links, codes or phone numbers.

## 5. Comments on the board

Samuel leaves comments on parts of the claude.ai page. On the team server page he sends them to Arc as messages.

- Reply to each comment in its own comment thread.
- Do not resolve a comment unless Samuel asks.
- If a comment asks for work outside the board, send it to the coordinator. Then reply in the comment where the work happens.

## 6. Update rules

- **Done** means merged and live, or the run closed with its record. A merged pull request that is still off until a Deploy is "code merged", not done.
- Lanes: **V0** is the bare minimum release (a customer signs in, buys a box, and the box is built with no hand step). **V0.5** follows V0 and is not on the path. **V1** is the first full feature set (Australian models, automatic restore). **Enterprise** is last.
- Restore scope (Samuel): automatic restore is V1. Manual restore for customers, with tested support lanes, is V0.5.
- Read every figure again from GitHub before you post. Count merged pull requests with the search API (`repo:arcforgelabs/platform is:pr is:merged merged:>=2026-10-08`).

## 7. What feeds it

- GitHub: `arcforgelabs/platform` pull requests and issues. Key issues: #215 (master build order), #231 (go-live audit), #1306 (go-public route), #1459 (first order Deploy, closed).
- Deploy records (`docs/tracking.md`).
- Project threads: the order runner and billing thread, the coordinator's summaries, the security reviews thread, the agent backup and import thread, the mail thread.
- Samuel's own words in the project chat and in board comments.

## 8. State at v71 (18 November 2026, 00:15 UTC)

766 pull requests merged since 8 October 2026. The first paid Ultra order was built end to end on 17 November, with no YubiKey and no retry.

**Left for V0 (3):**

1. **Shell isolation and restore tests.** A customer agent shell cannot reach another box or the gateway, and a box restores from its backup. Samuel made this a priority on 17 November. A thread works on it now.
2. **Customer support lane (new).** A simple UI that opens the support grant. The grant already exists in code: Cloudflare Access signs a short-lived SSH certificate only while the grant is open, and the box refuses it after the grant ends (`tofu/customers`, `ansible/roles/openclaw-gateway/tasks/support-ssh.yml`).
3. **Go-live audit (#231).** The Cloudflare read is done. More console reads are next. Each delete needs its own record and Samuel's go.

**V0.5:** manual restore for customers (code merged in #1482; support lanes next) and the own GitHub App for the order runner (platform repo only).

**Not V0:** the SendGrid sender waits on Samuel's sign-in on seat 4. Agent import from a stock OpenClaw backup, as a new agent behind the Cloudflare sign-in, has its own thread.

**16 parts done** on 16 and 17 November, among them: the first order, the standing minter (#1503), the models, the phone pager, Sentry in Grafana, the ABN and Stripe Tax, the console redesign (#1510), the account page and Golden Test (#1511, #1513), the price lock, self sign-up and the sign-in mail.

Merged since v70: #1514 (newest stable OpenClaw on new boxes), #1516, #1517, #1518 (update OpenClaw from the console), #1519, #1521, #1531 (Knowledge and Lossless on every new box).
