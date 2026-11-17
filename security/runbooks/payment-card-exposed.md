# Payment card exposed

Use this runbook when a payment card number, its expiry or its security code shows anywhere it should not: a chat, a screenshot, a log, a file, an email or model input.

## Rules

- Never copy, quote or repeat the card details. Do not write the last four digits either.
- The card is the risk. Removing copies does not remove the risk. Only a replaced card does.

## Steps

1. **Declare.** Create a Grafana Incident record (see [the security README](../README.md#grafana-incident)). Title: "Company card exposed in <place>". Severity: `Major`. Label: `security`. Write where the details showed and when. Do not write the details.
2. **Tell Samuel.** Post in the project chat, with notify on. Give the place and the time, and ask him to freeze the card.
3. **Freeze and replace (Samuel, hand step).** Samuel freezes the card and orders a new one in the bank app. An agent adds a timeline note when he confirms.
4. **Find the copies.** List each place that holds the details: chat history, screenshots, attached files, logs, model input, email. Add one task for each.
5. **Remove the copies.** Delete or redact each copy. A copy on one of our servers is a gateway step with a YubiKey approval link. Chat history and model input that cannot be removed are written down as known, with the card already replaced.
6. **Move the billing.** List each supplier billed to the old card. Samuel adds the new card in each one (hand step). An agent ticks each task.
7. **Check the statement.** Samuel checks the card statement for charges that we did not make, from the exposure date to the freeze.
8. **Review and close.** Ask how the details reached the place. Add a follow-up issue for a missing control, for example a chat or log filter for card numbers. Set `Debrief Status` and close the record.

## Lesson from earlier incidents

Mask or crop payment fields before a screenshot goes into any chat ([incident of 16 November 2026](../incidents/2026-11-16-company-visa-in-chat.md)).
