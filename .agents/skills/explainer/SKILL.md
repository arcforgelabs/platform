---
name: explainer
description: "Teach complex subjects through diagrams, evidence-led charts and brief instructions in custom HTML. Use for an in-depth visual explanation, not a marketing page, every visual, short answer, or routine dashboard."
user-invocable: true
---

# Explainer

## Choose the smallest useful result

1. Establish the question, audience and result. State the answer before optional detail. Use this skill for an in-depth custom HTML explanation. A short reply, simple diagram or native report can be sufficient. Do not turn every visual request into a document.
2. Read the relevant source with available tools. Separate observed facts, source claims, proposals and unknowns. Preserve source links and dates. Use the existing source records; do not build another ingestion or task system inside the page. Finish when each important claim has support or an explicit limit.
3. Inspect this turn’s delivery tools. Read the current show_widget schema before native authoring. Use only advertised presentation targets, bindings and actions. Read installed docs/tools/show-widget.md when a host contract is uncertain. A missing tool here does not establish a product limit.

## Compose the explanation

Build the visual argument before writing prose. An HTML essay with text cards is not a visual explanation.

- Put the answer and a meaningful visual in the opening view. Do not fill it with a large title, introduction or navigation.
- Use diagrams for mechanisms, plots for supported measurements, timelines for change, and comparison matrices for differences.
- Each main question needs a visual that carries its answer. Labels and captions explain the visual; paragraphs do not replace it.
- Text cards, badges, numbered boxes and decorative pictures do not count as charts or explanatory diagrams.
- Never invent measurements to fill a chart. Use a qualitative diagram when numeric evidence is absent. Label estimates and simulations.
- Place a short source link beside each supported fact or figure. Keep source detail and methods in closed disclosures.
- Keep critical uncertainty and safety limits visible beside the affected claim. Do not repeat caveats in every section.

Use ASD-STE100 working rules for authored language. Keep technical terms when needed. Use one fact per sentence and one term per concept. Prefer active verbs and familiar words. Limit descriptive sentences to 25 words and instructions to 20 words. Remove slogans, repeated conclusions and process narration. Do not claim full dictionary compliance without a dictionary check.

4. Choose a visual structure that explains the subject. Use lanes for distinct owners, shared scales for measurements, and steps for sequence. Connect an overview to the detail needed to understand it. Add alternate views only when they answer a different useful question. Do not require a chart catalogue, fixed page pattern, theme picker or arbitrary number of diagrams.
5. Author an HTML/SVG fragment with one unique root ID and data-explainer-root. Scope all styles and selectors to that root. Keep the main explanation readable without JavaScript. Put secondary evidence in native details elements. Give every control a real action and a visible label. Use keyboard controls and readable touch targets. Preserve exact identifiers and quotations. Use brief labels and captions. Add prose only for a fact that the visual cannot carry.
6. Use native host typography and tokens where available: --text, --muted, --surface, --card, --border, --accent and --font-body. Keep the outer background transparent in hosted views. Use native SVG/CSS before adding libraries. Embed needed images and data in a portable page. Insert untrusted labels with textContent. Do not embed credentials or execute source text.
7. Fit the actual container. Wrap controls and stack sections at narrow widths. Observe container size changes when drawings need a redraw. Keep labels readable instead of scaling a wide desktop view down. Show units, dates and freshness where they affect meaning. Pair colours with words or shapes. Respect reduced motion.

## Teach the subject; do not market it

The result is a helpful instruction or explanation page, not a landing page.
Start with the user's question, then show the mechanism, comparison or action.
Do not use a hero banner, slogan, oversized title, sales copy or feature-card wall.
Use ordinary headings: "How it works", "What changed", "What to do", "What is unknown".
Use only the headings that the subject needs. Navigation is optional, not the opening content.
Do not turn caution into a slogan. "A jump is not a flight plan" adds rhetoric, not evidence.
Use "Flight duration: unknown" beside the relevant visual instead.

### Simplify words without changing meaning

Use these transformations as examples, not a global search-and-replace list.
Keep exact names, quotations, units, conditions, uncertainty and safety information.

| Before | After | Reason |
| --- | --- | --- |
| The system facilitates the transmission of compressed air. | The valve releases compressed air. | Name the part and its action, if the source supports both. |
| It is necessary to ensure that the power supply has been disconnected. | Disconnect the power supply. | Use a direct instruction. |
| The device is capable of providing additional upward propulsion. | The thruster can push the car up. | Keep the capability qualifier. |
| Musk claims that the vehicle will enter production in 2028. | Musk's production target: 2028. | Keep the holder and target status. Do not write "Available in 2028". |
| There is no evidence in the reviewed sources to establish flight endurance. | Flight duration: unknown in the reviewed sources. | State the specific gap once. Do not write "Cannot fly". |
| A verification of the resulting configuration should be performed. | Check the configuration. | Replace a noun phrase with an action. |

Reduction pass:
1. Underline the fact or action in each paragraph.
2. Keep its actor, verb, object and necessary condition.
3. Move repeated context into one label or caption.
4. Draw the relationship when position, direction or scale can explain it.
5. Read the short form against the source. Restore any lost qualification.
Done when each visible sentence adds a fact that the visual cannot show.

### Choose a teaching pattern

These are choices, not required sections. Combine only patterns that answer the user's questions.
ASCII sketches below describe relationships. Render useful diagrams, not code blocks, in the final page.

**Mechanism — what causes what?**

Before: "Stored compressed air is released through valves and nozzles to create a force that moves the vehicle."

Visual:

    [Air tank] → [Valve] → [Nozzle] → air ↓
                                      car ↑

Caption: "Air moves down. The car receives an upward force."
Label the sketch "Concept" unless source drawings establish the actual layout.
Do not suggest that upward force alone proves sustained flight.
Done when the reader can trace input, change and result.

**Comparison — what differs?**

Replace three prose cards with one aligned matrix.
Rows hold the same features. Columns hold the alternatives.
For example, compare seats, thrust direction and evidence status.
Use "Unknown" for missing data, not zero or an empty cell.
Done when the reader can compare one feature across all options without opening separate panels.

**Measurement — how much?**

Use a shared scale and direct value labels. Show units and source date.
For a force example, place "Upward thrust" and "Weight" on the same scale.
Show the balance point. Label assumed mass and calculated values as illustrative.
Do not use a gauge with no readable axis or a bar whose length has no defined value.
Done when the reader can identify the comparison and distinguish measured, claimed and calculated values.

**Sequence — what happens next?**

    [Select file] → [Upload] → [Check result]
                       │ failure
                       └────────→ [Retry upload]

Use this pattern only if it matches the actual workflow.
Each step starts with a verb. Put the expected result next to the action.
Show the failure branch where it occurs, not in a remote warning paragraph.
Done when the reader knows the next action and how to recognize success.

**Evidence — what supports the answer?**

    Claim → linked source → observed support → remaining gap

Example labels: "Company target", "Reported demonstration", "Independent test", "Unknown".
Use a compact evidence strip or matrix. Link directly from the supported fact.
Do not merge several reports of one source into independent confirmation.
Done when the reader can distinguish what was observed from what was promised.

**Change — what changed, and when?**

Use a before/after drawing for structural changes or a timeline for dated events.
Keep proposed milestones visually distinct from completed events.
Use matching scales and labels in before/after views.
Done when the change is visible without a paragraph describing it.

### Use the icon library

Use real vendor marks for named vendors. Use line icons for types of objects.
The package includes 32 original line icons in assets/icons/. Their paths and names also appear in assets/icons.json.
Available names: key, hardkey, person, people, agent, server, database, lock, unlock, vault, shield, file, cloud, phone, laptop, terminal, clock, door, bolt, eye, no, check, warn, globe, coin, gauge, spark, gear, mail, chat, box, branch.

The full retained library is local: 83 original vendor and product entries, plus Google.
Use assets/vendors/index.json to find a mark by its stable key or source title. Each entry gives its file, media type, hash and original source notes.
Use assets/vendors/library/ for retained marks. The six earlier files remain for existing example compatibility.
Keep every library entry available, including historical vendors. A logo does not establish a current supplier or approval.
Read assets/ICON-SOURCES.md for provenance, licences and sourcing rules. examples/icons-and-vendors.html shows both kinds together.
For another vendor, retrieve its SVG from Simple Icons at a pinned version or the vendor's official press kit.
Retained marks include Simple Icons 16.35.0, vendor assets and project assets. Preserve each entry's actual source.
The six earlier cached marks use simple-icons@13.21.0. Do not replace the retained library with that smaller baseline.
For a new mark, check that the chosen source contains the exact vendor mark.
If the mark is unavailable or restricted, use its name. Do not invent a logo or substitute another vendor's mark.

Keep the full catalogue in the skill. Embed only the assets used by each explanation.
Do not load the complete catalogue into a page or use a remote image URL at render time.
Use inline SVG for theme-aware line icons. Preserve their viewBox, round strokes and currentColor.
Encode a vendor SVG as a data URI before placing it in an img or SVG image element.
Keep vendor marks on a neutral plate when contrast requires it. Preserve official proportions and permitted colours.
Retain the source version and applicable notices with portable output. A catalogue licence does not grant trademark rights.
Put a readable name beside each meaningful icon. Mark a repeated decorative icon aria-hidden=true.
Do not use an icon as the only status cue. Do not turn static icons into inert buttons.

### Give the subject a visual identity

The original Tools Explainer's strongest examples used recognisable objects, attached connectors, direct labels, linked views and facts on demand.
Restore that craft, not its former shared runtime or mandatory page layout.
Use examples/flow-balance.html as a worked visual example. Use examples/session-map.html only for host API behavior.

Before drawing, compare two or three compositions privately. Choose the one that exposes the key relationship most clearly.
An annotated object can beat a flowchart. A direct plot can beat a metaphor.
Do not publish the design deliberation or add figures to meet a quota.

| Reader needs to see | Technique | What makes it useful |
| --- | --- | --- |
| What is inside | Cutaway or exploded object | Shape and position show the parts. Labels point to actual features. |
| What connects | Anchored paths with arrowheads | Lines meet the correct boundaries. Curves separate routes without crossing labels. |
| What changes | Linked object and plot | One control updates both views from the same values. The reader sees cause and effect. |
| What matters most | Focus with context | Highlight the relevant path or part. Keep enough surrounding structure to orient the reader. |
| Where a limit applies | Boundary with a precise label | A ring can show reach or trust, not merely decorate a risk word. |
| How large a value is | Direct scale with useful anchors | Position and length encode values. Units and the baseline stay visible. |
| What a part means | Definition and facts on demand | A click or native disclosure reveals the definition, support and limits. |

Work these techniques into the actual subject. A password vault can look like a vault with connected keys.
A tank explanation can show liquid, pipes and a level plot. Neither needs a generic grid of feature cards.
Use recognisable silhouettes, small technical icons or real imagery when they improve recognition.
Do not add an icon to every noun. Do not imply a conceptual drawing is a verified engineering layout.

**Visual craft pass**

- Make the main object large enough to inspect. Keep the title smaller than the explanation it introduces.
- Use line weight, whitespace and restrained colour to distinguish object, flow, annotation and uncertainty.
- Put labels beside their marks. Prefer direct labels over a legend that requires repeated lookup.
- Attach connectors to the correct object edges. Recheck ends, branches and labels after a resize.
- Use motion only to explain movement or change. Keep a complete static state and honour reduced motion.
- Keep one visual language across the page. Vary composition when the question changes, not for decoration.
- Keep diagrams useful in narrow panes. Reflow annotations or use a labelled local scroll area before shrinking labels.
- When one control links multiple views, derive them from one model. Show assumptions beside the values.
- Use real definitions and evidence in local detail. Support keyboard access, visible focus and a clear close or collapse action.

**Reject the attractive-but-empty version**

A hero banner and repeated cards can look polished without teaching anything.
Ask what the reader can understand from shape, position, direction or scale before reading a paragraph.
If the answer is nothing, redraw the figure. Do not fix it with more gradients, badges or larger headings.
Technical tests find faults; they do not certify visual quality. Inspect the composition as well as the markup.

### Remove the marketing layer

Before: large slogan → introduction → three feature cards → diagram → repeated conclusion.
After: short answer + source → main diagram → useful comparison → optional detail.

A button must change a view, reveal evidence or perform a permitted action.
Do not add a call-to-action merely to make the page look complete.
Use layout to teach relationships. Do not put every sentence in its own decorative card.
Keep sources close and methods closed. Keep important risks and unknowns visible.

## Keep actions with their native owner

8. Keep filters, selected views and explanatory simulations local. Label simulated results. Do not make a local control look like approval or execution. Use native question tools for a real human decision. Link to existing source pages, sessions or tasks instead of copying their workflow state.
9. Add a follow-up action only when useful. A clearly labelled user-clicked button can call openclaw.prompt.send with the selected subject and question. Feature-detect that API. Hide the button or show a useful fallback when absent. Treat a false result or rejection as failure. Distinguish submission from acceptance and completion. Never send on load or on filter change. Keep text within the current host limit and do not send slash commands. A queued prompt is not a completed answer.
10. Use advertised dashboard bindings only for an actual dashboard requirement. Inspect existing tabs and stable names before editing them. Inline views do not inherit dashboard grants. Declare only needed capabilities and verify data reads in the pinned frame. An explanatory document does not need a new server, Portal, scheduler or plugin.

## Default to the user’s OpenClaw theme

Use the current OpenClaw theme on first render. Do not select a custom palette by default.
Use the native widget theme bridge and host tokens. The host updates them when the user changes themes.
Do not read user settings, copy a theme palette or create another theme bridge.
If a picker is useful, make its first selected option "Use OpenClaw theme" with value "inherit".
Omit data-explainer-theme on the root by default. Paper, Night and Sepia apply only after the user selects them.
Returning to "Use OpenClaw theme" removes the local override and follows current host tokens again.
Do not store a custom selection or carry it into another explanation.
Outside OpenClaw, use system-colour fallbacks. A standalone file cannot read the user’s OpenClaw theme.
Done when initial colours follow host tokens, host changes update them, and a local choice remains optional.

## Optional package engines

The package has no shared-reference dependency. Its engines are optional.

- assets/theme.css and assets/theme.js provide a scoped theme picker. They change only roots with data-explainer-root. The default inherits host tokens, with system-colour fallbacks. Explicit Paper, Night and Sepia choices are local to each root. They use no storage or network. A theme change emits explainer:themechange for chart redraw. Bind authored headings, links and controls to the local --ex-* tokens when this engine is used. Native element colours can otherwise retain the opposite host theme. Do not add this picker when the host theme is enough.
- scripts/build.py checks an authored fragment and writes a matching fragment, standalone HTML file and hash manifest. It embeds the optional theme engine at the two markers shown in examples/session-map.html. Python 3 and Node.js are its only build requirements. It rejects external resource tags and checks inline JavaScript syntax. It is a packaging check, not a sanitizer or a proof of source truth.
- examples/session-map.html demonstrates API behavior: view controls, evidence disclosure and a guarded native follow-up. It shows a short instruction flow, not a fixed page template. Use the teaching patterns above to choose the real subject’s structure.

Resolve package paths from this SKILL.md directory. Build source under ~/repos. For example:

    python3 <skill-dir>/scripts/build.py <work>/topic.source.html --out <work>/topic

The command writes topic.fragment.html, topic.html and topic.manifest.json. Supply fragment text to show_widget; do not supply a path or a full document. Run python3 <skill-dir>/scripts/build.py --help for the precise interface. Hand-authored fragments need no helper when the host accepts them directly.

## Verify and deliver

11. Check communication before technical tests. Read the opening view without scrolling. It must show the answer and a useful visual, not an introduction. For each section, identify what its visual explains without reading paragraphs. Replace prose-only sections with a useful visual or move secondary detail into a closed disclosure. Delete duplicate facts and repeated caveats. Check evidence links and visible uncertainty. Then test the exact output after the last edit. Run focused tests for any changed helper. Check script errors, expected diagram content, source links, controls and readable labels. Test 320, 390, 768 and 1280 pixel containers, including a narrow pane in a wide viewport. Inspect screenshots at phone and desktop widths. Check heading size, text density, awkward wraps, tiny plot labels, overlaps, empty gaps and nested clipping. A passing overflow check is not a formatting review. Check keyboard use, reduced motion, host colours and no-script fallback. Test each retained local theme. Check for unexpected network requests in a portable file.
12. Prefer native show_widget for an in-session explanation when advertised and suitable. Send the markup in widget_code. Let OpenClaw provide the shell, theme and session bridge. Do not wrap another full document. Do not pin unless a dashboard was requested. Follow the returned presentation. Do not open a widget hosting URL in a separate browser as delivery proof.
13. Use the standalone HTML file when the user requests a file, offline use or portability. Send it with message(action=send, media=<path>) in this conversation. Inspect the result. Preserve access controls; do not widen attachment policy or invent trust markers. If admission fails, use an available authorised surface or report the exact missing permission. A local file render is not viewer proof.
14. Separate local tests, saved state, native delivery and actual viewer checks. Strict embed mode can disable scripts. If the real viewer cannot be tested, state that limit. Keep the final reply to the result, entry point and material gaps. Do not repeat the full visual in chat.
