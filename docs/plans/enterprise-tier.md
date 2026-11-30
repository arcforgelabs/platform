# Enterprise tier gap scope

Status: scope and recommendation, read only (29 November 2026). Decisions recorded below. Visual page: https://claude.ai/artifact/VSkZiuUToJ8fxJjCXNSHRN (private to Samuel; this file holds all of its content).

The Enterprise tier is the annual plan at $12,000 to $15,000 a month, with a service level agreement, support and $60 a month for each seat. Two months free on annual. Payment is in advance only. The base tier ($500 to $700 a month, month to month) and the top tier ($100,000 to $145,000 a month) are out of scope except for the top-tier section.

## Decisions

- 29 Nov 2026 12:18 UTC, Samuel: uptime promise is **99.5 percent a month, replies in Australian business hours** ([#1954](https://github.com/arcforgelabs/platform/issues/1954)).
- 29 Nov 2026 12:18 UTC, Samuel: create GitHub issues for the 7 gaps that had none ([#1952](https://github.com/arcforgelabs/platform/issues/1952) to [#1958](https://github.com/arcforgelabs/platform/issues/1958), milestone V1 release).

## Summary

34 items: 3 built, 17 partly built, 14 not started.

| Area | Built | Partly built | Not started |
|---|---|---|---|
| Data and uptime | 1 | 6 | 1 |
| Identity and separation | 1 | 3 | 4 |
| Security operations | 0 | 4 | 3 |
| Support and service level | 1 | 2 | 2 |
| Trust and sale | 0 | 2 | 4 |

## Gap list

### Data and uptime

Data and uptime is the foundation: the stores, backups and checks that keep a customer working.

| Item | Status | Issues |
|---|---|---|
| [Console data](#a1) | Partly built | [#1909](https://github.com/arcforgelabs/platform/issues/1909) |
| [Sign-in service](#a2) | Partly built | [#1877](https://github.com/arcforgelabs/platform/issues/1877) |
| [Box backups](#a3) | Built | [#1482](https://github.com/arcforgelabs/platform/issues/1482) |
| [Restore and drill](#a4) | Partly built | [#1879](https://github.com/arcforgelabs/platform/issues/1879), [#725](https://github.com/arcforgelabs/platform/issues/725) |
| [Heartbeat alerts](#a5) | Partly built | [#1543](https://github.com/arcforgelabs/platform/issues/1543), [#1833](https://github.com/arcforgelabs/platform/issues/1833) |
| [Status page](#a6) | Not started | [#1851](https://github.com/arcforgelabs/platform/issues/1851) |
| [Staging island](#a7) | Partly built | [#1929](https://github.com/arcforgelabs/platform/issues/1929) |
| [Gateway rebuild](#a8) | Partly built | [#722](https://github.com/arcforgelabs/platform/issues/722), [#725](https://github.com/arcforgelabs/platform/issues/725) |

<a id="a1"></a>
#### Console data (partly built)

The console database holds accounts, orders and settings for every customer.

- Today the data is in Cloudflare D1, with no row security between customers.
- The move to PlanetScale Postgres in Sydney is built in code: schema, row-level security, nightly copy and restore test.
- Both PlanetScale databases exist. Each has one main copy and two standby copies in three zones.
- The cutover from D1 is not done. D1 stays read only for 14 days as the way back.
- Before cutover, database load metrics must reach Grafana with alerts at 80 percent.
- A buyer asks how one customer’s rows stay apart. Row-level security is the answer only after the cutover.
- Issues: [#1909](https://github.com/arcforgelabs/platform/issues/1909).

<a id="a2"></a>
#### Sign-in service (partly built)

The sign-in service is Keycloak, which every person uses to sign in to the console and to each box.

- Today one Keycloak server runs on one 4 GB box.
- A restart stops new sign-ins for about 12 seconds. People already signed in keep working.
- You approved a second box and its own PlanetScale database on 26 November.
- The database exists. The second box and the shared tunnel for two servers are not built.
- If the one box fails, nobody can sign in until it is rebuilt.
- Issues: [#1877](https://github.com/arcforgelabs/platform/issues/1877).

<a id="a3"></a>
#### Box backups (built)

Box backups are copies of each agent box, kept in a storage bucket that only that box can write to.

- Each box encrypts its backup on the box before upload.
- Each bucket has a key that reaches only that bucket.
- The console shows the backups for each box.
- This is the strongest separation point that a buyer will see today.
- Issues: [#1482](https://github.com/arcforgelabs/platform/issues/1482).

<a id="a4"></a>
#### Restore and drill (partly built)

A restore drill is a timed test that rebuilds a box or a store from its backup, and records how long it took.

- The console database has a nightly copy and a restore test job in code.
- Automatic customer restore from a box backup is an open issue.
- We have no measured restore time for a customer box.
- An uptime promise needs a restore time that we have proved.
- The gateway rebuild drill is also open.
- Issues: [#1879](https://github.com/arcforgelabs/platform/issues/1879), [#725](https://github.com/arcforgelabs/platform/issues/725).

<a id="a5"></a>
#### Heartbeat alerts (partly built)

A heartbeat is a small signal that each box sends often, so a missed signal raises an alert.

- The heartbeat code is merged.
- It goes live with a Grafana apply and a role run on each box.
- The phone pager for alerts is set in code but not turned on.
- Without it, an outage at night waits for someone to look.
- Issues: [#1543](https://github.com/arcforgelabs/platform/issues/1543), [#1833](https://github.com/arcforgelabs/platform/issues/1833).

<a id="a6"></a>
#### Status page (not started)

A status page is a public page that shows if each service is up, and the history of past outages.

- No status page exists.
- Console banners for service issues are a version 2 proposal only.
- A buyer with a service level agreement expects to see uptime without asking.
- It can use the heartbeat data, so it needs no new supplier.
- Issues: [#1851](https://github.com/arcforgelabs/platform/issues/1851).

<a id="a7"></a>
#### Staging island (partly built)

The staging island is a copy of the platform on a separate machine, where a change runs before it reaches customers.

- You chose to build it on the Boat machine on 27 November.
- The driver and the probe are in review.
- The key sitting and the box build come next.
- Without it, a bad change can reach every Enterprise box at once.
- Issues: [#1929](https://github.com/arcforgelabs/platform/issues/1929).

<a id="a8"></a>
#### Gateway rebuild (partly built)

The gateway is the one server that runs every deploy, build and key job for the platform.

- If the gateway is lost, no deploy or repair can run.
- The recovery runbook exists. A timed rebuild drill is open.
- Customer boxes keep running while the gateway is down.
- Fixes for a customer wait until the gateway is back.
- Issues: [#722](https://github.com/arcforgelabs/platform/issues/722), [#725](https://github.com/arcforgelabs/platform/issues/725).

### Identity and separation

Identity and separation is how people sign in, and how one customer stays apart from another.

| Item | Status | Issues |
|---|---|---|
| [Single sign-on](#b1) | Not started | [#1952](https://github.com/arcforgelabs/platform/issues/1952) |
| [Directory sync](#b2) | Not started | [#1953](https://github.com/arcforgelabs/platform/issues/1953) |
| [Customer admins](#b3) | Partly built | [#821](https://github.com/arcforgelabs/platform/issues/821), [#1413](https://github.com/arcforgelabs/platform/issues/1413) |
| [Security key rule](#b4) | Partly built | [#1191](https://github.com/arcforgelabs/platform/issues/1191), [#1212](https://github.com/arcforgelabs/platform/issues/1212), [#1715](https://github.com/arcforgelabs/platform/issues/1715) |
| [Workspaces](#b5) | Partly built | [#1871](https://github.com/arcforgelabs/platform/issues/1871) |
| [Box separation](#b6) | Built | none |
| [Leaver cut-off](#b7) | Not started | [#1928](https://github.com/arcforgelabs/platform/issues/1928) |
| [Secret field fix](#b8) | Not started | [#1775](https://github.com/arcforgelabs/platform/issues/1775) |

<a id="b1"></a>
#### Single sign-on (not started)

Single sign-on lets a customer’s staff sign in with the company account they already have, such as Microsoft or Google.

- Keycloak supports it through identity brokering, so it needs no new supplier.
- Almost every enterprise buyer asks for it first.
- It also lets the customer remove a leaver in one place.
- Each customer needs its own provider link inside its organisation.
- Issues: [#1952](https://github.com/arcforgelabs/platform/issues/1952).

<a id="b2"></a>
#### Directory sync (not started)

Directory sync adds and removes people on our side when the customer changes its own staff list.

- The standard for this is System for Cross-domain Identity Management (SCIM).
- Keycloak needs an extension for it. Picking one is a new install.
- It comes after single sign-on.
- Issues: [#1953](https://github.com/arcforgelabs/platform/issues/1953).

<a id="b3"></a>
#### Customer admins (partly built)

Customer admins are the customer’s own people who add, remove and set roles for their staff.

- Owners and admins exist in the console.
- The full self-service people page is open.
- Extra people are planned at A$58 a person a month. The new seat price is $60.
- The seat price must charge on the annual plan too.
- Issues: [#821](https://github.com/arcforgelabs/platform/issues/821), [#1413](https://github.com/arcforgelabs/platform/issues/1413).

<a id="b4"></a>
#### Security key rule (partly built)

The security key rule makes an account owner sign in with a hardware key or a passkey.

- The owner’s sign-in rule is in code.
- Staff step-up needs a hardware key, but the console can only add a passkey.
- An enterprise buyer will want to set this rule for all its people.
- Issues: [#1191](https://github.com/arcforgelabs/platform/issues/1191), [#1212](https://github.com/arcforgelabs/platform/issues/1212), [#1715](https://github.com/arcforgelabs/platform/issues/1715).

<a id="b5"></a>
#### Workspaces (partly built)

A workspace is a group inside one customer account that holds the boxes and people of one department.

- The design is locked: account, then workspace, then box.
- It is version 1 work. Version 0 has one organisation only.
- A large customer needs it to keep departments apart.
- Row-level security on the new database supports it.
- Issues: [#1871](https://github.com/arcforgelabs/platform/issues/1871).

<a id="b6"></a>
#### Box separation (built)

Box separation is the set of walls around each customer box.

- Each box has its own sign-in door that admits only its account.
- Each box has its own tunnel, its own backup bucket and its own key.
- The weak points are the shared console store and one shared support address on every box.
- The page about how customers are kept apart has the full detail.
- Issues: none.

<a id="b7"></a>
#### Leaver cut-off (not started)

Leaver cut-off ends every session and device of a person at the moment that the customer removes them.

- Today a removed person can keep a box session for up to 24 hours.
- The issue is open and not started.
- A buyer’s security team asks this in almost every review.
- Issues: [#1928](https://github.com/arcforgelabs/platform/issues/1928).

<a id="b8"></a>
#### Secret field fix (not started)

The secret field is the form where a box admin adds a secret, such as a key for another service.

- The form shows the secret value in plain text while you type.
- It is an open security issue.
- It is a small fix, so it goes in phase 1.
- Issues: [#1775](https://github.com/arcforgelabs/platform/issues/1775).

### Security operations

Security operations is how we watch for attacks, and what we do when one happens.

| Item | Status | Issues |
|---|---|---|
| [Go-live clean-up](#c1) | Partly built | [#231](https://github.com/arcforgelabs/platform/issues/231), [#1906](https://github.com/arcforgelabs/platform/issues/1906) |
| [Security watch](#c2) | Partly built | [#1435](https://github.com/arcforgelabs/platform/issues/1435), [#779](https://github.com/arcforgelabs/platform/issues/779) |
| [Incident response](#c3) | Partly built | [#1429](https://github.com/arcforgelabs/platform/issues/1429), [#1436](https://github.com/arcforgelabs/platform/issues/1436), [#1437](https://github.com/arcforgelabs/platform/issues/1437) |
| [Phone pager](#c4) | Partly built | [#1449](https://github.com/arcforgelabs/platform/issues/1449) |
| [Software list](#c5) | Not started | [#1433](https://github.com/arcforgelabs/platform/issues/1433) |
| [Audit log export](#c6) | Not started | [#1957](https://github.com/arcforgelabs/platform/issues/1957) |
| [Outside test](#c7) | Not started | [#1958](https://github.com/arcforgelabs/platform/issues/1958) |

<a id="c1"></a>
#### Go-live clean-up (partly built)

The go-live clean-up removes every key, box and personal detail that the platform does not need.

- The gate covers 10 core platforms and 22 clean-up lines.
- On 26 November only 1 line was closed.
- Six lines need your sign-in. Four need a named delete.
- An enterprise questionnaire asks who holds each key. This audit is the answer.
- Issues: [#231](https://github.com/arcforgelabs/platform/issues/231), [#1906](https://github.com/arcforgelabs/platform/issues/1906).

<a id="c2"></a>
#### Security watch (partly built)

Security monitoring collects security events from every box and raises an alert on an attack.

- Wazuh agents run on the OpenBao servers since 27 November.
- Customer boxes do not send security events yet.
- The choice between Wazuh and other tools is open.
- Issues: [#1435](https://github.com/arcforgelabs/platform/issues/1435), [#779](https://github.com/arcforgelabs/platform/issues/779).

<a id="c3"></a>
#### Incident response (partly built)

Incident response is the written process for an attack: stop it, find the damage, fix it and tell the customer.

- The process is a proposal.
- No process exists to trace damage after a key is stolen.
- No test has proved the process from start to end.
- An agreement must say how fast we tell a customer.
- Issues: [#1429](https://github.com/arcforgelabs/platform/issues/1429), [#1436](https://github.com/arcforgelabs/platform/issues/1436), [#1437](https://github.com/arcforgelabs/platform/issues/1437).

<a id="c4"></a>
#### Phone pager (partly built)

The phone pager calls the person on call when a critical alert fires.

- Grafana on-call is in code and not turned on.
- Today only one person is on call.
- A pager is the smallest step to a response-time promise.
- Issues: [#1449](https://github.com/arcforgelabs/platform/issues/1449).

<a id="c5"></a>
#### Software list (not started)

A software parts list names every package in our builds, so we can find a known flaw fast.

- The issue is open and not started.
- Buyers and auditors ask for it more each year.
- It needs a tool such as Dependency-Track. That is a new install.
- Issues: [#1433](https://github.com/arcforgelabs/platform/issues/1433).

<a id="c6"></a>
#### Audit log export (not started)

Audit log export sends a customer the record of who did what in its account and on its boxes.

- The console keeps an activity list.
- No export to the customer’s own security tools exists.
- Support actions must name the staff person, as your support design says.
- Issues: [#1957](https://github.com/arcforgelabs/platform/issues/1957).

<a id="c7"></a>
#### Outside test (not started)

A penetration test is a paid attack by an outside firm, with a written report of what it found.

- No test has run.
- It is a new supplier and a new spend, so it needs your approval.
- Many buyers ask for the report summary before they sign.
- Run it after phases 1 to 3, so it tests the real Enterprise build.
- Issues: [#1958](https://github.com/arcforgelabs/platform/issues/1958).

### Support and service level

Support and service level is the help a customer gets, and the times and numbers we promise.

| Item | Status | Issues |
|---|---|---|
| [Support tickets](#d1) | Built | [#1813](https://github.com/arcforgelabs/platform/issues/1813) |
| [Support access](#d2) | Partly built | [#1534](https://github.com/arcforgelabs/platform/issues/1534), [#1902](https://github.com/arcforgelabs/platform/issues/1902) |
| [Uptime agreement](#d3) | Not started | [#1954](https://github.com/arcforgelabs/platform/issues/1954) |
| [Support cover](#d4) | Not started | none |
| [Fleet updates](#d5) | Partly built | [#1523](https://github.com/arcforgelabs/platform/issues/1523) |

<a id="d1"></a>
#### Support tickets (built)

Support tickets let a customer, or its agent, ask for help from the console.

- Tickets are live since 25 November.
- The console sets how much each agent can read or write.
- A later bridge to Chatwoot is planned.
- Issues: [#1813](https://github.com/arcforgelabs/platform/issues/1813).

<a id="d2"></a>
#### Support access (partly built)

Support access is a timed grant from the customer that lets our staff into one box.

- The grant page is merged and waits for a console deploy.
- Grants last 4 hours, 1 day, 3 days or 7 days.
- Today staff use one shared support name on every box. Your design wants each person’s own name.
- An enterprise buyer will ask who can reach its boxes, and when.
- Issues: [#1534](https://github.com/arcforgelabs/platform/issues/1534), [#1902](https://github.com/arcforgelabs/platform/issues/1902).

<a id="d3"></a>
#### Uptime agreement (not started)

The service level agreement (SLA) is the contract text that states uptime, response times and the credit when we miss them.

- No text exists yet.
- It must match what one operator can deliver.
- You set the target on 29 November: 99.5 percent a month, replies in Australian business hours.
- A credit is a part of the month’s fee given back.
- About 3.6 hours of downtime a month is inside the promise.
- Issues: [#1954](https://github.com/arcforgelabs/platform/issues/1954).

<a id="d4"></a>
#### Support cover (not started)

Support cover is who answers, and in which hours.

- Today you and the agents answer.
- No named second person or after-hours roster exists.
- A promise of 24 hours a day needs at least a second person.
- Issues: none.

<a id="d5"></a>
#### Fleet updates (partly built)

Fleet updates let an owner update OpenClaw on many boxes in one step.

- One box at a time works today from the console.
- Many at once is version 1 work.
- A customer with many departments will have many boxes.
- Issues: [#1523](https://github.com/arcforgelabs/platform/issues/1523).

### Trust and sale

Trust and sale is the proof, the agreements and the checkout that a buyer needs to sign.

| Item | Status | Issues |
|---|---|---|
| [Trust page](#e1) | Not started | [#1956](https://github.com/arcforgelabs/platform/issues/1956) |
| [Security audit](#e2) | Not started | none |
| [Contracts](#e3) | Not started | [#1955](https://github.com/arcforgelabs/platform/issues/1955) |
| [Australian data](#e4) | Partly built | [#1137](https://github.com/arcforgelabs/platform/issues/1137), [#798](https://github.com/arcforgelabs/platform/issues/798) |
| [Chat retention](#e5) | Not started | [#799](https://github.com/arcforgelabs/platform/issues/799) |
| [Enterprise price](#e6) | Partly built | [#1694](https://github.com/arcforgelabs/platform/issues/1694), [#1413](https://github.com/arcforgelabs/platform/issues/1413) |

<a id="e1"></a>
#### Trust page (not started)

The trust page is one public page that shows our controls, suppliers and proof to a buyer.

- A proposal from 26 October builds it from files in git.
- It was not approved or built.
- It also gives ready answers for the buyer’s security questionnaire.
- It needs no new supplier.
- Issues: [#1956](https://github.com/arcforgelabs/platform/issues/1956).

<a id="e2"></a>
#### Security audit (not started)

A security audit is an outside check that ends in a certificate, such as ISO 27001.

- The 26 October plan says: start the audit when the first enterprise contract asks.
- An audit takes months and costs thousands of dollars.
- The trust page and the clean-up audit are the first steps to it.
- Issues: none.

<a id="e3"></a>
#### Contracts (not started)

The contracts are the main service agreement and the data processing agreement that the buyer signs.

- No contract text exists.
- A lawyer is a new supplier and a new spend.
- The service level agreement is a schedule inside the main agreement.
- Payment is in advance only, as you set on 27 November.
- Issues: [#1955](https://github.com/arcforgelabs/platform/issues/1955).

<a id="e4"></a>
#### Australian data (partly built)

Australian data means that chats and model calls stay in Australia for a buyer who needs it.

- Claude on Amazon Bedrock in Sydney and Melbourne is set up.
- The OpenAI zero retention request waits on OpenAI sales.
- A private embeddings service in Australia is low priority.
- Issues: [#1137](https://github.com/arcforgelabs/platform/issues/1137), [#798](https://github.com/arcforgelabs/platform/issues/798).

<a id="e5"></a>
#### Chat retention (not started)

Chat retention is a setting that deletes a customer’s chats after a time that the customer picks.

- Today chats stay forever.
- The issue is open at low priority.
- Many security teams set a limit in their policy.
- Issues: [#799](https://github.com/arcforgelabs/platform/issues/799).

<a id="e6"></a>
#### Enterprise price (partly built)

Enterprise checkout is the annual price and the seat price in Stripe and the console.

- An annual Team price with 2 months free is in code.
- No Enterprise price exists in the catalogue.
- The seat issue says A$58. Your new seat price is $60.
- Payment is in advance, by invoice or card.
- Issues: [#1694](https://github.com/arcforgelabs/platform/issues/1694), [#1413](https://github.com/arcforgelabs/platform/issues/1413).

## Recommended build order

Each phase builds on the last. Phases 3 and 4 hold steps that need Samuel: a new install (directory sync extension) and new suppliers (lawyer, penetration test firm).

### Phase 1: Finish the core (now)

Phase 1 finishes the version 0 work that every Enterprise promise stands on.

- It cuts the console database over to PlanetScale.
- It builds the second sign-in server.
- It closes the go-live clean-up gate.
- It deploys the support access page and turns on the phone pager.
- It fixes the plain-text secret field.
- All of it is approved scope already. RoboForge can run it.
- Items: Console data ([#1909](https://github.com/arcforgelabs/platform/issues/1909)); Sign-in service ([#1877](https://github.com/arcforgelabs/platform/issues/1877)); Go-live clean-up ([#231](https://github.com/arcforgelabs/platform/issues/231), [#1906](https://github.com/arcforgelabs/platform/issues/1906)); Support access ([#1534](https://github.com/arcforgelabs/platform/issues/1534), [#1902](https://github.com/arcforgelabs/platform/issues/1902)); Secret field fix ([#1775](https://github.com/arcforgelabs/platform/issues/1775)); Phone pager ([#1449](https://github.com/arcforgelabs/platform/issues/1449)).

### Phase 2: Keep the promise (uptime backbone)

Phase 2 builds what we need to keep, measure and prove an uptime number.

- Heartbeat on every box, and a status page from the same data.
- A timed restore drill for a customer box and for the gateway.
- The incident process, tested once from start to end.
- The staging island, so a change is tested before it reaches a customer.
- No new supplier is needed.
- Items: Heartbeat alerts ([#1543](https://github.com/arcforgelabs/platform/issues/1543), [#1833](https://github.com/arcforgelabs/platform/issues/1833)); Status page ([#1851](https://github.com/arcforgelabs/platform/issues/1851)); Restore and drill ([#1879](https://github.com/arcforgelabs/platform/issues/1879), [#725](https://github.com/arcforgelabs/platform/issues/725)); Incident response ([#1429](https://github.com/arcforgelabs/platform/issues/1429), [#1436](https://github.com/arcforgelabs/platform/issues/1436), [#1437](https://github.com/arcforgelabs/platform/issues/1437)); Staging island ([#1929](https://github.com/arcforgelabs/platform/issues/1929)); Gateway rebuild ([#722](https://github.com/arcforgelabs/platform/issues/722), [#725](https://github.com/arcforgelabs/platform/issues/725)).

### Phase 3: Enterprise sign-in (identity) — needs Samuel for a new supplier or install

Phase 3 adds the sign-in features that an enterprise buyer checks first.

- Single sign-on with the customer’s own provider.
- Leaver cut-off that ends sessions at once.
- Customer admins and workspaces for departments.
- Directory sync needs a Keycloak extension. That is a new install, so it needs your approval.
- Single sign-on and leaver cut-off are enough for a first buyer. Directory sync can follow.
- Items: Single sign-on ([#1952](https://github.com/arcforgelabs/platform/issues/1952)); Directory sync ([#1953](https://github.com/arcforgelabs/platform/issues/1953)); Customer admins ([#821](https://github.com/arcforgelabs/platform/issues/821), [#1413](https://github.com/arcforgelabs/platform/issues/1413)); Leaver cut-off ([#1928](https://github.com/arcforgelabs/platform/issues/1928)); Workspaces ([#1871](https://github.com/arcforgelabs/platform/issues/1871)); Security key rule ([#1191](https://github.com/arcforgelabs/platform/issues/1191), [#1212](https://github.com/arcforgelabs/platform/issues/1212), [#1715](https://github.com/arcforgelabs/platform/issues/1715)).

### Phase 4: Trust pack (proof for the buyer) — needs Samuel for a new supplier or install

Phase 4 writes the proof and the contracts that a buyer’s security and legal teams read.

- The service level agreement, the main agreement and the data terms.
- The trust page and ready questionnaire answers.
- Audit log export and the software parts list.
- An outside penetration test.
- A lawyer and a test firm are new suppliers. They need your approval and spend.
- Items: Uptime agreement ([#1954](https://github.com/arcforgelabs/platform/issues/1954)); Contracts ([#1955](https://github.com/arcforgelabs/platform/issues/1955)); Trust page ([#1956](https://github.com/arcforgelabs/platform/issues/1956)); Audit log export ([#1957](https://github.com/arcforgelabs/platform/issues/1957)); Software list ([#1433](https://github.com/arcforgelabs/platform/issues/1433)); Outside test ([#1958](https://github.com/arcforgelabs/platform/issues/1958)); Support cover (none); Security watch ([#1435](https://github.com/arcforgelabs/platform/issues/1435), [#779](https://github.com/arcforgelabs/platform/issues/779)).

### Phase 5: Sell (first customer)

Phase 5 opens the Enterprise price and signs the first customer.

- The annual Enterprise price and the $60 seat go into Stripe and the console.
- Australian data, chat retention and fleet updates go in when a buyer asks.
- Start the ISO 27001 audit when the first contract asks for it.
- You can sell to a first customer as a design partner after phase 3, with phase 4 in progress.
- Items: Enterprise price ([#1694](https://github.com/arcforgelabs/platform/issues/1694), [#1413](https://github.com/arcforgelabs/platform/issues/1413)); Australian data ([#1137](https://github.com/arcforgelabs/platform/issues/1137), [#798](https://github.com/arcforgelabs/platform/issues/798)); Chat retention ([#799](https://github.com/arcforgelabs/platform/issues/799)); Security audit (none); Fleet updates ([#1523](https://github.com/arcforgelabs/platform/issues/1523)).

## What can break an uptime promise today

### Missed uptime promise

A missed uptime promise is a month where a customer has less uptime than the agreement states.

- Each miss costs a service credit.
- Five known single points of failure can cause it today.
- Phases 1 and 2 close four of them.
- The fifth, one person on call, needs a second person or a lower promise.

### Box server lost

Each customer box is one server with no standby copy.

- A lost server needs a rebuild and a restore from backup.
- We have no measured restore time.
- Fix: the timed restore drill in phase 2.
- The top tier can add a standby server.

### Sign-in box down

The sign-in service runs on one box.

- A restart stops new sign-ins for about 12 seconds.
- A lost box stops all new sign-ins until a rebuild.
- Fix: the second sign-in server in phase 1.

### Gateway lost

The gateway runs every deploy and repair job.

- Boxes keep running without it.
- No fix can reach a customer until it is rebuilt.
- Fix: the timed gateway rebuild drill in phase 2.

### Nobody sees it

An outage at night has no pager and no status page.

- The phone pager is in code and not turned on.
- No status page exists.
- Fix: the pager in phase 1 and the status page in phase 2.

### One person on call

Every human step, such as a security key touch, needs you.

- A repair that needs a key touch waits for you.
- No second person is named.
- Fix: promise Australian business-hours response, or name a second person.
- This is why the target is 99.5 percent, not 99.9 percent.

## What the top tier adds

The top tier ($100,000 to $145,000 a month) moves each customer onto its own stack. PROPOSAL, NOT APPROVED.

### Shared platform (Enterprise tier)

The shared platform is the sign-in service, console and gateway that every customer uses.

- Each customer gets its own boxes, doors, tunnels and backup buckets.
- Customers share the sign-in service, the console database and the gateway.
- Row-level security and separate organisations keep the shared data apart.
- This is the right model for $12,000 to $15,000 a month.

### Enterprise customer (Enterprise tier)

An Enterprise customer has its own boxes on the shared platform.

- Its people sign in with single sign-on.
- It pays annually, in advance.
- It gets the service level agreement and support.

### Own stack (Top tier)

An own stack is a sign-in service, database and gateway for one customer only.

- Nothing is shared with another customer.
- It can run in the customer’s own cloud account.
- Customers connecting their own Vultr or Linode account is open work.
- Self-hosted gateway enrolment is open work too.
- It needs a shared cluster to keep the cost sane.

### Standby boxes (Top tier)

Standby boxes are a second copy of each box in a second place, ready to take over.

- They make 99.9 percent or more possible.
- They double the server cost.
- A load test at 15 to 20 heavy users is open work.

### Private models (Top tier)

Private models are models that run on compute in Australia for this customer only.

- A private embeddings service in Australia is an open low-priority issue.
- Large models need graphics servers, which is a new spend.

### Your added value (Top tier)

Your added value is the work that you said the top tier needs from you.

- Custom agent workflows built for the customer.
- A named engineer and 24 hours a day cover.
- Government or bank level audits, such as the Australian government assessment, if the buyer needs it.
- This page cannot scope it. It is your product choice.

Related open issues: [#1880](https://github.com/arcforgelabs/platform/issues/1880) customer cloud accounts, [#1580](https://github.com/arcforgelabs/platform/issues/1580) self-hosted Gateway enrolment, [#798](https://github.com/arcforgelabs/platform/issues/798) private embeddings in Australia, [#841](https://github.com/arcforgelabs/platform/issues/841) load test.

## Sources

Read on 29 November 2026 from open issues, merged pull requests and `docs/plans/` in this repository, at main `ed87858`. Status changes after that date live in each linked issue; the issue wins when it differs from this file.
