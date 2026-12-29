# Protected plugin release metadata preflight

`plugin-clawhub-release.yml` validates with the official reusable workflow,
checks existing environment protection before requesting approval, then re-reads
that protection and environment-secret metadata after approval. A missing or
denied read blocks publication; the workflow never creates the environment.

Keep the direct pinned [official reusable workflow](https://github.com/openclaw/clawhub/blob/9eff61d0da2252e143016651fe5846134e4e6149/.github/workflows/package-publish.yml).
The reviewed policy change permits versions of only that named workflow through
`openclaw/clawhub/.github/workflows/package-publish.yml@*`.
This does not select or update the executable version. Repository review must
keep the reusable workflow and official CLI source at the same full immutable
commit. Other eligible repositories need their own version-review controls.
See [policy ownership and deployment](../../tofu/github/README.md#private-platform-actions-allowlist).
Source merge does not install the helper or change live policy.

The metadata checks below are Platform additions, not upstream requirements.

## Read credential (source only; grant not applied)

Both preflight jobs use the existing Barnacle App (`GH_APP_ID` and
`GH_APP_PRIVATE_KEY`), not the platform-runner App or its gateway key. The
official `actions/create-github-app-token` action is pinned at
`64ab729a6294000f5aa4a4bc0b73d1f32bc45510`. Each job requests only repository
`arcforgelabs/platform`, Actions:read and Environments:read (plus GitHub’s
implicit metadata access). Its token output reaches only the local Python
`preflight` step, not the reusable workflow, package code, CLI upload, artifacts
or job outputs. The App private key reaches only the pinned official action.
`skip-token-revoke: false` keeps its post-job revocation enabled.

As of 4 December 2026, live Barnacle metadata has Actions:read but no
Environments grant. Complete the minimum read grant within the authorized
release task, without another chat approval. GitHub still requires the App
permission and installation acceptance. This source patch applies no live
grant. Keep the repository selection unchanged.
Token-creation failure has an explicit blocking diagnostic; there is no PAT,
GITHUB_TOKEN, fallback App, gateway-root key or copied-credential fallback.
HTTP metadata errors also fail closed without logging response bodies.

Samuel accepted account-wide ClawHub scope and reports saving the token in
Bitwarden under Arc Forge publishing. The label proves no scope or expiry.
The shared environment is 'clawhub-release'. Its secret is
'CLAWHUB_RELEASE_TOKEN'. Samuel can place the token through GitHub's own UI.
Follow [manual setup](../../docs/operations/clawhub-release.md). Do not expose
it to an agent, save it in source, or use a repository secret. Manual setup
needs no gateway installation or activation. Release checks still apply.

The optional [gateway placement tool](../../docs/operations/fergus-release-token.md)
uses the same fixed destination after a reviewed installation. It is not a
prerequisite for manual placement. Never run both writers. Retain all existing
placement intents and receipts; do not reset them for this change.
Fergus, HubSpot, Artifact Review, Linux Desktop Browser, Model Instructions and Xero have enabled upload paths.
Each package keeps its own build proof and exact-run approval.

For Artifact Review, a release run must record signed GitHub build provenance
for the sole ClawPack tarball before requesting publication approval. The signing
job downloads the same run's package and receives no publishing secret. Verify
the tarball with `gh attestation verify <tarball> --repo arcforgelabs/platform
--signer-workflow arcforgelabs/platform/.github/workflows/plugin-clawhub-release.yml
--source-digest <release-commit>`. Compare the registry download and installed
files independently against the signed tarball's payload.

## Pinned action source contract

All links below refer to the exact action revision above:

- [action.yml](https://github.com/actions/create-github-app-token/blob/64ab729a6294000f5aa4a4bc0b73d1f32bc45510/action.yml)
  declares `permission-actions` and `permission-environments` with read/write
  levels, `repositories`, token output and the `dist/post.cjs` cleanup hook.
- [lib/main.js](https://github.com/actions/create-github-app-token/blob/64ab729a6294000f5aa4a4bc0b73d1f32bc45510/lib/main.js)
  passes explicit permissions and repository names to installation-token auth,
  masks the output and retains cleanup state. It does not increase App grants.
- [lib/post.js](https://github.com/actions/create-github-app-token/blob/64ab729a6294000f5aa4a4bc0b73d1f32bc45510/lib/post.js)
  revokes with `DELETE /installation/token` unless skipped or already expired.
  A revocation failure is reported by the action; this is a cleanup mechanism,
  not evidence of live revocation from offline tests.

The workflow’s entire SHA-256 is pinned by `PROOF_SOURCES` in
`platform-public-guard`; any workflow change needs that owner hash refreshed
and fresh review. The other two proof-source hashes are unchanged.

## Delivery and publication

A green publish run means ClawHub accepted the exact submission. The runner
does not wait for scans. Check the summary for the publication state.

- **Pending** means ClawHub returned a matching name, version, source commit,
  release ID and attempt ID. The job saves a delivery receipt and a resume key.
  Do not upload again. Wait for the workstation check or use the status action.
- **Published** means ClawHub also confirmed publication in the initial reply.
  Only that reply produces a publication receipt in the upload run.
- **Failure** means a check failed, delivery was refused or the response could
  not be verified. Inspect the run and registry before retrying. A network
  error can happen after the registry received the upload.

The artifact includes the approval, a filtered attempt record and the applicable
receipts. The raw CLI response stays on the runner. A later scan verdict does
not change the original delivery result.

### Automatic public checks outside Actions

Run `python3 -I scripts/plugin-release/watch.py /private/path/status.json` every
15 minutes on one signed-in operator workstation with Python 3.11+ and
GitHub CLI 2.50+ with Actions read access. Use a private, persistent folder and one instance at
a time. Stop the schedule to disable checks. No release token is needed.
The checker reads the last seven days of main release runs (up to 1,000),
including successful deliveries and cancelled runs with saved attempts. It checks each pending version
against its registry digest, falling back to the approved archive digest.
A different fingerprint requires review. The JSON records the public AI scan,
not an authenticated receipt. A missing version may still be pending or blocked.
Failures to read are retried on the next tick. After 24 hours of observation
unresolved entries become `needs-review`. Check the file for these, identity
mismatches and suspicious scans. The workstation must be online to run.
A later public result cannot change the original run or approve a release.

For a private status check, dispatch Plugin ClawHub Release on main with
the same plugin, leave `dry_run` enabled and set `resume` to
`VERSION@ATTEMPT_ID`. Approve the protected status read. This takes one
snapshot without building or uploading. Check `publicationStatus` in the
summary. A successful read can still show pending. Do not rerun the original
upload. An empty `resume` retains the usual validation and release modes.

## Focused offline proof

```sh
python3 -I scripts/plugin-release/test-release.py
python3 -I ansible/roles/gateway-runner/tests/test-platform-public-guard.py
actionlint .github/workflows/plugin-clawhub-release.yml
zizmor --offline --config .github/zizmor.yml .github/workflows/plugin-clawhub-release.yml
git diff --check
```

These tests cover source binding, protected environment metadata, credential
refusal without fallback, and same-run artifact approval. They do not mint a
real token or prove live App grants, GitHub admission, secret custody or release.
