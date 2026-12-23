# Approved credit adapter

Inactive. Compose ContractCredits with the private Awards authority. No direct
request handler or HTTP client is installed. Use the same serial account lock
for issuance, renewal, mapping changes and spend admission. Keep the tenant
frozen during configuration. This first-credit path requires a dedicated,
empty contract and one spend balance. Multiple concurrent awards need a
separate allocation policy.

The authenticated gateway supplies verified_terms from durable, request-bound
configuration. Verify production tenant, exact active account, product,
shared usage eligibility, rate card and whole-AUD pricing unit independently.
Pin the original UTC hour start and exact end before submission. Reject any
unbilled activity from that hour and any independent payment, overage,
collection or automatic top-up configuration, including external services.
Recheck the journal's exact Staff decision immediately before the edit.

Use authenticated POST only on api.metronome.com. Reject redirects, non-200
responses, duplicate JSON members, stale observations and incomplete results.
Decode fractional amounts as Decimal. Keep read_contract separate from the
restricted single-attempt edit_once capability. Never retry a submission,
including on timeout or conflict. Recover only via Awards.read using the
[contract API](https://docs.metronome.com/api-reference/contracts/get-a-contract-v2).
The original award ID is the uniqueness key and non-secret credit name.
Never place names, emails or approval links in that field.

The [contract edit API](https://docs.metronome.com/api-reference/contracts/edit-a-contract)
requires ending_before on each one-time access segment. A null internal expiry
requires a verified renewal service. Until installed, schedule_supported must
return false for that case. Terms.extend only builds an end-date edit for the
same provider credit and item IDs before expiry. Require durable prior terms,
an approved replacement end, unchanged owner, active no-collection guards and
a separate renewal authorization. Persist the planned edit before sending.
Read the same IDs back against the new terms before advancing the schedule.
A missed deadline or ambiguous response requires investigation. Never add
money, create another item, or extend a promotion with an explicit expiry.
