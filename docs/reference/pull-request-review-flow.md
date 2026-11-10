# Platform pull request review route

Read the unchanged [upstream review guide](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/docs/reference/pull-request-review-flow.md) for review selection and its fallback.
Use the OpenClaw harness’s existing `local-clawsweeper-review` skill and its qualified runner.
Do not install another engine or copy that general skill into this repository.
If local ClawSweeper is unavailable, record the concrete failure and select the documented autoreview fallback.
A hosted fallback needs an existing authorized target. Do not install an App or disclose private source to obtain one.
An unavailable route is a review gap, not a clean review.
Use the final committed range. Resolve verified actionable findings and preserve independently required review and security gates.
Record review range, outcome and limitations in the PR Evidence section from the current template.
Repository context stays in the owning issue and PR. A reviewer does not automatically read other sessions.

## Adopted source routes

<a id="p24"></a>
- [P24 — Single review route](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/docs/reference/pull-request-review-flow.md#L33).
<a id="p47"></a>
- [P47 — Explicit hosted review](https://github.com/openclaw/openclaw/blob/d59f00281eb02167a86b57c42f04b2b59ed203fe/docs/reference/pull-request-review-flow.md#L131).
