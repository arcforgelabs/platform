# Handover: V1 launch marketing kit

State on 18 November 2026. For the Arc session that takes over marketing mail. Read `docs/marketing/README.md` (rules, files, Arc steps) and `tofu/website/README.md` § Marketing mail (how lists fill) first.

## Where it stands

| Part | State |
| --- | --- |
| SendGrid account | Free trial (Email API + Marketing Campaigns) until **16 Jan 2027**. Limits: 100 contacts in all, 100 marketing emails a day. Shared IP, no warm-up. |
| Domain | `news.arcforge.au` authenticated, link branding verified (Deploy #1497). |
| Signed event webhook | On; `POST /mail-events` refuses unsigned events (401). |
| Sender | `10032530`, "Arc Forge", verified. From the `hello` mailbox at `news.arcforge.au`, reply to `hello` at `arcforge.au`. Postal address = Samuel's home address for now (his choice, 17 Nov). Never write that address in the repo, a page or a chat. |
| Unsubscribe group | "Arc Forge marketing", `35186`. |
| Lists | 9 lists, ids in `tofu/website/sendgrid.auto.tfvars`. **All hold 0 contacts** (Arc readback, PR #1506 comment). |
| Drafts | 8 Single Sends saved as **Draft**, unscheduled, each to one list: `onsale-team-server`, `onsale-starter`, `onsale-standard`, `onsale-pro`, `onsale-free`, `onsale-own-cloud`, `onsale-personal`, `news-2026-12`. HTML = `docs/marketing/emails/`. |
| One-email guard | `sendgrid_sent` (tofu/website) merged in #1506 (f215436). **Not applied yet**: the next website apply updates the Worker. |
| Mail sent | None. No test send yet either (step 4 of the Arc handoff was skipped). |

## Rules that do not change

- Consent `notify-2026-11-16`: a product list gets **one** email, when that product goes on sale. In the same pull request that records the send, add the product to `sendgrid_sent`, then apply tofu/website.
- The News list gets **at most one email a month**. Every feature launch goes in the monthly news: second Tuesday, 10:30 am Adelaide time.
- Customers hear about features only through the News list and the console. Feature notes by account mail were declined (Samuel, 17 Nov).
- Enterprise ("Let's talk") gets no marketing send. Samuel replies by hand (`emails/enterprise-reply.txt`).
- No send of any kind without Samuel's own typed line, for example `send onsale-team-server`. One line = one email to one list.
- Copy: short, features per price, for a small business owner with 5 to 20 staff. No coding words, no words for one trade, no "data stays in Australia", no agent-software product names. Words live in `copy.json`; run `node docs/marketing/build-emails.mjs`, then reload the changed draft in SendGrid.

## Open items, in order

1. **Why 0 contacts.** Check whether anyone signed up (`notify_requests` in the `arcforge-website-leads` database) and whether the 15-minute copy job runs (a `SENDGRID_SYNC` log line; Deploy #1497 step 5 is still open). If rows exist but SendGrid is empty, the copy job is broken: fix before any send.
2. **Privacy page.** arcforge.au/privacy promises to name the email service before the first marketing email. Add Twilio SendGrid (United States, overseas recipient) in the website repo. Needs Samuel's merge line.
3. **Website apply** at or after f215436, so `sendgrid_sent` support is live (Deploy record first).
4. **Test send** of `onsale-team-server` to Samuel only. Check links, image, unsubscribe.
5. **First real send** (Ultra list, only if it has contacts): Samuel's `send onsale-team-server`. At most 100 a day. Next day read bounces and spam reports; a spam report rate over 0.1% stops the next send. Then add `team-server` to `sendgrid_sent` and apply.
6. **News 1, Tuesday 8 December 2026.** Before it, check each gated item in `copy.json` (`news.news-2026-12.items[].gate`). Drop an item that is not live. Rebuild, reload the draft, test send, then Samuel's `send news-2026-12`.
7. **Other launches** (Starter, Standard, Pro, Free, Your cloud, Personal): send each one's draft on the day its buy button works from start to end. Check the price on the live pricing page first.
8. **SendGrid plan**: Samuel picks a paid plan or another sender by **5 January 2027** (trial ends 16 January).
9. **Business address**: after the first one or two paying customers, Samuel gets a business address; change it on sender `10032530` only. No code change.

## Links

- Kit page (diagrams, calendar, gates): https://claude.ai/artifact/FazNqr1aUqbvAeXNVeswyB
- PR #1506 (guard + kit) and its Arc readback comment.
- Deploy #1497 (SendGrid domain, webhook).
- Ad test plan (no spend without Samuel's go): customer-avatar work, A$200, 7 days.
