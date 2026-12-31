# Source proof

This records source acceptance, not production installation.

- SDK: official openclaw package 2026.11.10-beta.1, exact peer pin.
- Build: npm run build passed with the documented prebuilt native UI manifest.
- Store/model: npm test passed 42 focused tests.
- Browser: npm run test:browser passed with the built native UI bundle, the actual
  backend registration and a loopback host adapter at 1280×1000 and 390×844.
- Browser cases: normal details control, pointer/touch selection, keyboard selection,
  grouping, explicit clear, offset-root region crop, nonblank preview, Save with zero
  sends, note reload, Cancel with zero sends, explicit admission and transport-failure
  preservation with no blind resend. No external requests or page errors occurred.
- Stored source bytes: SHA-256 and UTF-8 length matched submitted source, including
  Unicode. Region PNG retrieval passed through the bound native read tool.
- Package: npm pack --dry-run verified backend, inspector and native JS/CSS assets.
- Security: sparse/hostile payloads, PNG/base64 bounds, cross-session access,
  authority revocation, version conflicts, reset isolation and duplicate handoffs passed.

Independent design review identified an inherited-CSP boot blocker. The fixed public,
code-only inspector route replaces the inline-nonce approach. The browser harness
uses stock-style script-src self and the restrictive child policy without a relaxation.

Independent source review found four P2 defects: stale cleared targets, crop-origin
error, missing region context for agents and reused conversation-reset notes. Source
corrections add an explicit clear message, element-relative crop origin, bound PNG
retrieval plus intersecting locators, and host sessionId isolation. A corrective review
then found retained root margins in the raster clone. Normalizing clone positioning
fixed it; an 80×80 red/blue region now passes exact pixel-alignment assertions.
Live theme updates also pass in both viewport fixtures. The existing CI lane now
includes artifact-review; workflow lint remains PR CI proof.

## Limits and pending checks

The host adapter supplies synthetic session authority and composer results. It is not
an installed Gateway, an authenticated real viewer, a physical phone or real chat.
Production installation/enabling and Gateway changes are outside this task's authority.
Actual native activation, deployed CSP/proxy behavior, host receipt and visible chat
delivery remain installation acceptance gates. Keep the current Artifact Maker picker.
No existing artifact, agent-skills source, live setting or permission changed.

The attempted full TypeScript check received SIGKILL on this memory-constrained host.
The focused build uses esbuild; it does not claim a passed full SDK typecheck.
The stock plugins build/validate authoring commands reject raw definePluginEntry
without tool/feature authoring metadata. The documented prebuilt renderer contract
works in the local host adapter. Do not report those authoring commands as passing.

Local screenshots and machine results live under ignored .proof/ for this task.
The browser test regenerates them and closes its own server, browser and temporary DB.
