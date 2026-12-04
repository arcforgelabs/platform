# GitHub proof media

## PR visual proof

Make the problem and the change understandable without reading the diff. This
standard covers visual changes to the web UI, macOS, iOS, and Android apps. It is
for PR evidence, not App Store or Google Play screenshots, release assets, or
routine diagnostic captures. Leave those capture/upload pipelines and their
output directories unchanged.

1. **Choose the comparison.** The implementing agent chooses the affected user
   flow, representative state, annotation targets, short labels, and a readable
   annotation palette suited to the captured image and theme. Do not ask
   the user to mark screenshots or supply coordinates. Cover affected platforms
   and materially different states, not an automatic four-platform matrix.
2. **Capture the product.** Use the existing platform workflow: [Control UI
   E2E](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/.agents/skills/control-ui-e2e/SKILL.md), [iOS E2E](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/.agents/skills/ios-e2e/SKILL.md), or the
   actual macOS/Android app on a device or emulator. Use current main for before
   and the change for after; identify both revisions. Match viewport/window,
   theme, data, interaction state, crop, and scale. Fixtures may supply data to
   the real app; disclose them and emulation. A recreated screen or DOM edit is
   not implementation proof. Capture during focused verification rather than
   running the same flow again just for media.
3. **Explain on copies.** Preserve the clean frames. Generate separate annotated
   copies from those same frames using [measured annotations](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/.agents/skills/proof-video/references/annotations.md).
   Mark the specific defect before and the resulting behavior after. Annotations
   explain the evidence; they do not replace behavior assertions or prove backend
   effects. Keep PR artifacts separate from store/release assets.
4. **Inspect and present.** Check both versions at full size and intended PR
   display size. The clean pair shows the actual UI; the annotated pair explains
   the change. Follow the layout below and the [delivery gate](#screenshot-completion-gate).

### Comparison layout

Keep both pairs visible in the PR: **annotated before/after first, clean
before/after second**. Never hide either pair in a disclosure or behind a gallery
link. Use two columns when text remains readable. For wide captures, stack
Before then After within each pair instead of shrinking them to fit. Keep enough
surrounding UI to understand the state.

Example for a narrow/mobile comparison; replace the four URL placeholders with
uploaded images and write alt text describing the actual observation:

```markdown
### Annotated comparison

| Before                                                | After                                                         |
| ----------------------------------------------------- | ------------------------------------------------------------- |
| ![Repeated account highlighted](BEFORE_ANNOTATED_URL) | ![Single account and source highlighted](AFTER_ANNOTATED_URL) |

### Clean comparison

| Before                                           | After                                         |
| ------------------------------------------------ | --------------------------------------------- |
| ![Before: account shown twice](BEFORE_CLEAN_URL) | ![After: account shown once](AFTER_CLEAN_URL) |
```

Add one short caption naming the scenario, before/after revisions, and any
fixture or emulator limitation. Add another comparison only for a materially
different effect. Videos and larger galleries are optional supplements, not
extra work required by this standard.

## Upload and delivery

- Read only for authorized, inspected, sanitized capture publication.
- Captions, narration cues, zooms, fast-forward idle time: [proof-video dev skill](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/.agents/skills/proof-video/SKILL.md) first. Mocked Control UI/native captures + cue sidecar supported; raw proof preserved, burned-in MP4 output. Attach inspected polished MP4; never commit generated media.
- Use an admitted media tool or protected Octopool when it advertises `--attach`.
- Keep the proof file and body file in private task storage if no upload route is available.
- Never extract tokens or call an upload endpoint directly.
- This source migration enables no upload service.
- Uploads retain repository visibility. Exclude private desktop details, identifiers, model routes and secrets.

## Error, empty, and loading states

A PR that adds or changes an error, empty, or loading state includes a real
capture of **each changed state**, even when the change is copy-only. This also
covers tool and server errors presented to a reader, slash command replies, and
channel notices. A string assertion or a screenshot of the happy path alone
cannot show whether the failure, empty result, or wait is understandable.

- Trigger the state through the actual product. Capture the sentence with its
  surrounding controls. For an existing state, retain comparable before/after
  frames. For a new state, show its entry condition and rendered outcome.
- For nested details, capture both the plain sentence and expanded **Show
  details**. Verify that disclosure is available only when there is useful detail.
- For setting recovery, follow the action to the exact setting and show its
  scroll/highlight result. For a docs recovery link, verify the existing section
  explains the outside-Control-UI fix.
- Channel notices need captures from real channels, covering the formatted
  linked phrase, the plain-text phrase plus address, and the words-only form when
  no reachable address exists. Label synthetic causes or fixture inputs. A mock
  adapter result does not replace the real channel rendering or prove delivery.
- Removing an ellipsis is copy-only cleanup. Preserve existing loading behavior.
  Do not add a spinner or animation to satisfy this requirement. New loading
  animation is separately scoped UI work.
- Keep every changed state inspectable in the PR evidence. Lead with the most
  representative comparison, and put broader state coverage in a linked gallery
  or evidence comment. Apply the existing sanitization and delivery gate below.

### Why this gate exists

The human-readable-errors workshop found a loading message presented as an empty
state and status examples teaching ellipses rather than showing the actual wait.
Text that says an agent may still be working is not proof of an empty result.

## Screenshot completion gate

- Visual appearance/rendered UI change: inspected, sanitized before/after screenshots in originating chat AND upload/embed in PR body or body-linked comment.
- Successful chat attachment delivery satisfies chat gate. No user's-browser rendering check, visibility question, or block for inability to inspect chat.
- Verify PR images render before merge/completion. Local files/private inspection/chat-only/logs/tests/review approval/artifact-manifest links insufficient. Galleries/videos supplement, never replace screenshots.
- Known attachment/upload failure = delivery blocker; repair or report. Only explicit user waiver exempts destination.
