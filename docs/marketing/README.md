# Marketing mail kit

Drafts and rules for marketing email on Twilio SendGrid (`news.arcforge.au`). How the lists fill is in [tofu/website/README.md](../../tofu/website/README.md#marketing-mail). Nothing here sends mail. Every send needs Samuel's own line, for example `send onsale-team-server`.

## Files

| Path | What it is |
| --- | --- |
| `copy.json` | All words: sender, subjects, preheaders, plan rows, news items, social post lines. Change words here only. |
| `build-emails.mjs` | `node docs/marketing/build-emails.mjs` writes `emails/` from `copy.json`. |
| `emails/onsale-<product>.html` | The one on-sale email for each product list (7). |
| `emails/news-2026-12.html` | The first monthly news. |
| `emails/enterprise-reply.txt` | Samuel's personal reply to a "Let's talk" enquiry. Not sent by SendGrid. |

## Rules

- Consent `notify-2026-11-16`: a product list gets **one** email, when that product goes on sale, then the product goes in `sendgrid_sent` (tofu/website). The News list gets **at most one email a month**, so every feature launch goes in the monthly news (second Tuesday, 10:30 am Adelaide time).
- A news item goes in only when it is live on the send day. A Draft price is checked again on the send day.
- Copy: write for a small business owner with 5 to 20 staff; short lines; features for each price. No coding words, no words for one trade, no "data stays in Australia", and no product names of the agent software.
- Trial limits until 16 Jan 2027: 100 contacts in all, 100 marketing emails a day.

## Before the first send

1. Samuel picks the footer postal address.
2. Arc makes the sender (below).
3. The privacy page names Twilio SendGrid (United States).
4. `sendgrid_sent` exists in tofu/website (this guard).
5. Arc loads the drafts, unscheduled (below).
6. Test send to Samuel only.
7. Samuel types `send <email name>`.
8. Send at most 100 a day; read bounces and spam reports the next day. A spam report rate over 0.1% stops the next send.

## Arc handoff: sender and drafts (no send)

Session `sendgrid-marketing-kit`, seat 3 browser; Samuel signs in to SendGrid there. Start only after step 1 is done.

1. Marketing > Senders > Create New Sender: from name `Arc Forge`, from the `hello` mailbox at `news.arcforge.au`, reply to the `hello` mailbox at `arcforge.au` (both in `copy.json`), company `Arc Forge Labs`, the address Samuel picked. If SendGrid asks to confirm by email, stop and report.
2. Marketing > Contacts: record the contact count of each of the 9 lists and the total. Change nothing.
3. Marketing > Single Sends > Create > Blank template > Code editor: one draft for each `emails/*.html` file (8), pasted as it is. Name = file name without `.html`. Subject and preheader from `copy.json`. Sender Arc Forge. Unsubscribe group "Arc Forge marketing" (35186). Recipients: the list in `copy.json` (`onsale.<key>.list`; News for news). **Do not schedule. Do not send.**
4. `onsale-team-server` only: one Send Test to the account owner's address.
5. Report: sender id, the 9 counts and total, the 8 draft names. No keys and no contact addresses.
