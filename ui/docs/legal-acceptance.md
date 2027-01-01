# Individual acceptance in the console

Each receipt belongs to one signed-in person across their console accounts.
It records no business authority. Keep signed contracts separate.
Privacy is linked and its fingerprint records the notice offered.
Only the Terms of Service and Acceptable Use Policy require agreement here.
The record says the user clicked. It cannot establish that they read the pages.

## Version numbers

Platform labels each document with the first console legal release that included that wording. For example, 2027.1.2 is the second January 2027 release in Adelaide. The first recorded release was #3202 on 1 January 2027. Public PDF edition names are separate.

After importing the reviewed manifest, run `node scripts/number-legal.mjs 2027.1` from ui with Node 24. Use the actual release year and month. Commit the new entry with the manifest. Never change previous entries. Rebuilding a release or restoring existing text keeps its original number. Look up each receipt by document and full hash in legal-versions.json.

## Release

1. Keep `legal_release` empty for the first deploy. Review the website export and Platform release checks in #3093. Compare all six pages with the approved business export. Keep every previous body in the private legal history.
2. Check the live Worker bindings. Both CONSOLE_PG and CONSOLE_PG_SYSTEM select PostgreSQL. CONSOLE_PG_ADMIN alone only enables setup. Apply the additive migration on the active store through the approved console job. Keep the corresponding migration for copies and rollback. Check residency, access, retention and removal obligations before recording personal data.
3. Verify with a disposable identity on a separate preview. Test the signed-out path, a new user, a retry, a second user and a changed release. Review staff access separately.
4. The setting covers all console users. Leave it empty while notice periods, prepaid terms or different contracts require exceptions. Before activation, verify that every affected person is eligible. For a mixed rollout, add eligibility rules first. Record any required notices separately.
5. For an approved deployment set `legal_release` to the current full terms hash, a dot and the full legal/use hash. A mismatched pin stops customer requests. Clear the setting before a change of wording unless the matching pin ships in the same release. To stop enforcement clear the setting and redeploy. Preserve receipts and pre-existing commitments.

## Cookie choices

Use the [Zaraz Consent API](https://developers.cloudflare.com/zaraz/consent-management/api/) only for optional tools. With no configured tools the console links to the published privacy choices page. A terms receipt never grants tracking permission.

Before enabling the zone configuration, review automatic script injection and keep automatic modal display off. Limit loading to approved hosts. Assign each optional tool to its actual purpose and verify no events fire before opt-in. Verify rejection and withdrawal in Settings → General. Keep the existing script policy. No advertising, analytics or paid overage setting is required by this change.
