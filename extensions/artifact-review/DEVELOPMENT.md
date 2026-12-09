# Artifact Review

A native OpenClaw plugin for a parallel review copy of static HTML and SVG.
It does not replace existing artifacts or their notes.

## Status

Source implementation. Not installed or enabled on any production Gateway.
The browser harness uses the built native bundle and a local host adapter.
It is not proof from an installed Control UI or a real chat delivery.
Keep the Artifact Maker picker until installed-viewer acceptance passes.

## What agents author

Use Artifact Maker for visual composition, flows, diagrams, icons, logos,
meaningful CSS motion, reduced-motion support and accessible static output.
Do not add a picker, screenshot renderer, note store or chat bridge to each page.

Call artifact_review_publish with title, complete html and its sha256.
The tool requires its host-selected session and agent. The input cannot choose them.
Read the entire source, including every continuation, before computing the hash.
The tool compares that hash, stores the submitted UTF-8 bytes and returns their
byte count and hash. The native viewer reads the saved bytes and verifies both.
Publishing the same bytes in the same session reuses that revision.
Different bytes create a parallel revision, never an overwrite. A host sessionId
separates conversation resets even when the source bytes stay identical. Old notes
remain stored; a new conversation cannot reuse their handoff locks or send them.

Compatible artifacts use static HTML, SVG, embedded PNG/JPEG/WebP, CSS,
internal anchors and native details/summary controls. Stable data-review-id,
data-review-label and space-separated data-review-for attributes improve target
names and attached-arrow/label links. Structural HTML/SVG paths also work.

Authored scripts, event handlers, forms, frames, objects, external navigation,
remote resources and SVG scripting are not supported. JavaScript apps and
Canvas/WebGL content need another renderer. This viewer is not transparent
inspection of show_widget, Files, Canvas or arbitrary websites.

## Review flow

1. Open Artifact Review from the native tool result.
2. Leave Inspect off to use normal static document controls.
3. Select Inspect for precise HTML/SVG targets. Group adds targets on phones too.
4. Focus the document, use Up/Down to choose, then Enter to select with a keyboard.
5. Use Region and drag over visible content. Check its nonblank preview.
6. Add a comment and select Save note. Save sends nothing.
7. Use Edit note to change an Unsent note, or Prepare chat handoff to select new notes.
8. In Plugins → Advanced → Customize UI → Composer, select Review handoff.
9. Select Load review draft, check it, then Confirm review send.

Do not overwrite an existing chat draft. Keep it first.
Notes are **shared with current session writers**, not private to one reviewer.
Read-only participants are not supported by this SDK's write-participation hook.
Saved notes survive reload, tab closure and plugin remount through SQLite.
The unsaved editor uses account-bound, tab-local host recovery storage only.
Unavailable recovery storage blocks editing. There is no global browser-store fallback.

Load review draft does not send. It records a pending handoff before placing text
in the host composer. This also covers the built-in Send button and keyboard paths.
The SDK has no receipt callback for those other paths; they remain pending/unknown.
Only Confirm review send records the boolean returned by the host composer.
True means **admitted**, not delivered. False means rejected. An exception or
missing result is unknown. No outcome removes notes.

Cancel, transport failure, account change and reload never trigger a resend.
Pending, admitted and unknown notes cannot be sent again through this plugin.
Check the actual chat after an unknown outcome. There is no reset/retry shortcut.
Rejected notes need a fresh explicit preparation after reloading saved notes.
Edits to locked notes are refused. Agents can use artifact_review_read with the
review ID for saved note metadata, or add noteId to receive its region PNG.
The tool uses the current host conversation identity, never an input session. Notes from other revisions stay separate.
Concurrent edits use a version check; a conflict preserves the local editor.

## Security boundary

Native UI uses the signed-in viewer's authority. It owns Save and chat gestures.
Generated markup never enters the native DOM. DOMPurify removes active content.
The child runs with sandbox=allow-scripts, without allow-same-origin.
Its CSP denies API connections, nested frames, objects, forms and external assets.
A MessagePort is transferred on each frame load and closed on disposal.
The child receives only mode/theme data. It cannot save notes or invoke Gateway RPC.
The parent validates target counts, text, finite bounds, image bytes and pixels.

The shared inspector is a fixed, content-hashed classic script. A public exact
plugin HTTP route serves only this code, without credentials or artifact data.
This is necessary because srcdoc inherits stock Control UI script-src self.
An inline nonce cannot relax that inherited policy. No core CSP change is needed.
The document's own policy permits only the exact runtime URL.

Backend methods declare operator.write, profileAccess=required and sessionAccess.mode=write. The inline descriptor also requires operator.write.
The host owns participation and role checks. The plugin checks the current handler,
current session grant and exact stored agent/session before each effect or read.
A resource ID, SHA, display name or document payload does not grant access.

Limits: 192 KiB source, 4,000 elements, 32 selected targets, 16 attached references,
50 notes per revision, 2,000 characters per comment, 100 handoff attempts,
3 MB combined notes and 128 MiB serialized store budget. Captures use at most
4 million pixels; oversized or blank captures fail instead of saving a blank image.
The store never evicts existing artifacts or notes automatically.
The backup resource includes artifact-review; stop the plugin before a raw database
file copy, or use SQLite-aware backup so the WAL is included consistently.

## SDK and existing options checked

Pinned and exercised against openclaw 2026.11.10-beta.1.
This is the official openclaw package, not an “Open Core SDK” dependency.

Public imports:
- openclaw/plugin-sdk/plugin-entry: backend entry and v2 tool factory.
- openclaw/plugin-sdk/control-ui: native inline view, panel and composer replacement.

[Feature plugin docs](https://docs.openclaw.ai/plugins/feature-plugins) describe
native surfaces and their trust boundary. [Widget docs](https://docs.openclaw.ai/tools/show-widget)
describe stock isolated widgets, themes and whole-widget exports. Neither contract
exposes a universal cross-origin DOM inspector or a host hook for inserting one
into existing frames. This is a bounded contract check, not proof that no plugin exists.
The existing Flow extension supplied repository packaging conventions.
DOMPurify 3.5.1 supplies maintained HTML/SVG sanitization. html-to-image 1.11.13
supplies reusable DOM rasterization; its latest registry modification was April 2025.
The plugin owns the missing review workflow, not a general design suite.
A bounded ecosystem search also found browser-panel Inspect/Annotate, the diffs
viewer and a standalone preview-annotation script. None supplies this installed
revision-bound artifact workflow. That search does not establish global absence.

The installed plugins build/validate authoring commands require metadata from
standard tool/feature helpers. A raw definePluginEntry has no such metadata.
The build therefore uses the documented prebuilt native UI manifest contract,
with esbuild and content-hashed JavaScript/CSS assets. It does not patch core or
pretend a feature tool's nested jsonResult is a valid native inline descriptor.

## Development

Node 24 or newer:

~~~sh
npm ci --ignore-scripts
npm run build
npm test
npm run test:browser
npm pack --dry-run
~~~

The browser proof requires an existing Chromium. Set CHROMIUM_PATH when its
location differs from the harness default. The harness binds loopback only,
uses a temporary store and closes its browser/server on completion.
Build output is not committed. The root manifest retains the built native entry
so npm packaging includes the native renderer. Rebuild before packing.

## Remaining acceptance and coordination

Production installation/enabling, Gateway config/restarts and upstream publication
are not authorized by this source build. No grants or live settings changed.
An operator must approve a named installation target and reviewed source.
Then verify the actual authenticated native panel, runtime asset route, phone and
keyboard use, exact submitted/saved source bytes, preview and host chat receipt.
Real delivery needs a visible message in the frozen owning session, not a true
admission boolean. Keep this distinction in any release report.

Do not edit agent-skills or remove its current picker here. After that acceptance,
its owner can teach this tool and retire the duplicated picker runtime separately.
The original maintenance design and its owner remain untouched.
