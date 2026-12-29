# Manual ClawHub release setup

## Destination

- Repository: private `arcforgelabs/platform`.
- Environment: `clawhub-release`.
- Environment secret: `CLAWHUB_RELEASE_TOKEN`.
- Value: Samuel’s existing Bitwarden item, **Arc Forge publishing**.

The token is account-wide. Shared names do not narrow its permissions.
Fergus, HubSpot, Artifact Review, Linux Desktop Browser, Maintenance, Model Instructions and Xero have enabled upload paths.
Each release requires package proof and approval for its exact artifact.

## Plugin icons

Use the black Arc Forge mark on a white tile for Platform's ClawHub plugins.
Copy the tile from `extensions/local-browser/assets/icon.png` to
`assets/icon.png` in the plugin. Include that file in the staging payload and
the npm package allowlist. Verify it appears in the ClawPack before approval.
ClawHub reads the icon from a published release.

## Protect the environment first

Open [GitHub environments](https://github.com/arcforgelabs/platform/settings/environments).
Open `clawhub-release`. Keep these rules:

1. Enable Required reviewers. Select the users or teams authorized to approve releases.
2. Set Prevent self-review to the policy you want for these reviewers.
3. Disable administrator bypass.
4. Save the protection rules.
5. Select Selected branches and tags under deployment branches.
6. Add one Branch rule named `main`. Add no tag rule.
7. Leave the wait timer off. Add no custom protection rule.

If a required control is unavailable, stop. Do not weaken the rules.

## Add the token privately

Inspect the environment secret names first. If `CLAWHUB_RELEASE_TOKEN`
already exists, stop for reconciliation. Do not overwrite it. Check that no
other human, gateway tool or automation can place the token at the same time.

Select Add environment secret. Use `CLAWHUB_RELEASE_TOKEN` as its name.
Paste the existing token directly from Bitwarden. Save it. Do not use a
repository secret or variable. Never send the token through chat, agent tools,
source, logs or a screenshot. Keep any old Fergus secret and environment intact.
Do not reset or remove gateway placement intents or receipts.

Manual entry needs no admin gateway. It does not prove token identity,
publication permission, secret equality, or a successful upload. GitHub does
not reveal a saved secret value. Record human placement as reported, then use
the protected release checks for separate acceptance evidence.

## After placement

Report only that the secret was saved. Do not dispatch a real release yet.
The leak-guard key, real-key proof, protected rehearsal, metadata access and
exact-package approval remain separate gates. Manual token placement neither
bypasses those gates nor authorizes a customer installation.

The GitHub stack adopts the shared environment. Its owner must reconcile
existing branch-rule IDs before any later plan. GitHub owns the shared
reviewer list and self-review policy. OpenTofu preserves these settings.
The source list is a safe creation seed, not a required reviewer identity.
The legacy environment remains
in source; this change must not destroy or replace it.
