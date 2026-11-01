import json
COLS = [
 ("cloudflare","Cloudflare","cloudflare"),
 ("tailscale","Tailscale","tailscale"),
 ("linode","Linode (Akamai Cloud)","linode"),
 ("github","GitHub","github"),
 ("grafanacloud","Grafana Cloud","grafanacloud"),
 ("providers","Model and channel providers","xai, anthropic, openai, gemini, telegram"),
 ("bw_pm","Bitwarden password manager","bitwarden"),
 ("bw_sm","Bitwarden Secrets Manager","bitwarden"),
 ("yubikey","Yubico YubiKey","yubico"),
 ("sops","SOPS with age","sops"),
 ("openbao","OpenBao (planned)","openbao"),
 ("tofu","OpenTofu state","opentofu"),
 ("server","On each server","linode + openclaw (holder, not a vendor)"),
 ("workstation","Operator workstations","(holder, not a vendor)"),
 ("agents","Agents and Cursor","cursor (+ the shared agent machine, not on the map)"),
]
CI = {c[0]:i for i,c in enumerate(COLS)}
# 4 Revoke here, 3 Holds, 2.9 Holds? (to confirm), 2.5 Interim, 2 Guards, 1 Planned, 0 none
R=[]
def row(id, label, name, tier, rank, store, users, blast, trigger, pattern, cells, d, x, layer=""):
    v=[0]*len(COLS)
    for k,val in cells.items(): v[CI[k]]=val
    R.append(dict(id=id,label=label,name=name,tier=tier,rank=rank,layer=layer,store=store,usedBy=users,
      blastRadius=blast,rotationTrigger=trigger,rotationPattern=pattern,cells=v,
      popup=dict(t=label,l="Secret class · "+tier+" risk (rank %d of 17)"%rank,d=d,x=x)))

row("S3","S3 — Cloudflare master token","Cloudflare master token","Critical",1,
 "Samuel's Bitwarden password manager, plus a protected file on each operator workstation where setup has run. Kept out of OpenBao by design.",
 "The Cloudflare command-line tool on Samuel's and the agents' workstations. It mints every narrower Cloudflare token.",
 "The whole Cloudflare account: all domain name records, Access sign-in rules, tunnels, Workers and R2 storage. Every customer's front door. It can mint children with any permission except a new master.",
 "Workstation loss, offboarding of any agent or person that had the file, compromise. Scheduled re-mint every 12 months is proposed, not decided.",
 "Overlap: mint new, re-run setup, prove, revoke old. Needs the break-glass global key each time. Zero downtime.",
 {"cloudflare":4,"bw_pm":3,"workstation":3,"yubikey":2,"agents":2.9},
 "The Cloudflare master token is the account-owned key that can create every other Cloudflare token Arc Forge uses. It has no expiry and no network limit, so whoever holds a copy holds the account.",
 ["Highest risk in the estate: it reaches every customer's domain records, sign-in rules and tunnels.",
  "Lives in Samuel's Bitwarden vault and is copied to a protected file on each workstation where setup has run.",
  "Which machines hold that file is still being confirmed, so the agent column shows a question mark.",
  "Revoke it at Cloudflare, not just in the vault: a deleted vault item does not stop a stolen copy.",
  "Re-minting it needs the Cloudflare global key, which is break-glass material guarded by YubiKey.",
  "Stays out of OpenBao on purpose: it is the root that mints everything, so it stays with people, not machines.",
  "Fewer copies and a network allow-list are proposed to shrink its reach."],
 layer="key")
row("S17","S17 — Break-glass material","Break-glass material","Critical",2,
 "Samuel's Bitwarden password manager, behind YubiKey. No machine copies.",
 "Samuel only.",
 "Account-level and total, by design: the Cloudflare global key and recovery codes, Bitwarden organisation recovery, the Linode account and its console passwords, later the OpenBao unseal shares and the age recovery key.",
 "Any use at all, a change of custodian. Checked every quarter that it still opens.",
 "Manual, Samuel only. Rotate after every use.",
 {"cloudflare":4,"linode":4,"bw_pm":3,"yubikey":2,"openbao":1},
 "Break-glass material is the small set of account-owner keys and recovery codes kept for when everything else has failed. It can undo or rebuild anything, so its only controls are who holds it and noticing when it is used.",
 ["Holds the Cloudflare global key, Bitwarden recovery, the Linode account and console passwords.",
  "Kept only in Samuel's Bitwarden vault, unlocked by a YubiKey hardware key.",
  "No agent, server or workstation file ever holds a copy.",
  "Every use should raise an alert, and every use is followed by rotating what was used.",
  "A quarterly check proves it still opens, the YubiKey works and the Linode console works.",
  "OpenBao unseal shares join this set once OpenBao exists (planned)."])
row("S12","S12 — GitHub credentials","GitHub credentials","Critical",3,
 "Personal access tokens held by agents and coding tools today. Interim: a GitHub App key in Bitwarden Secrets Manager. Planned: OpenBao, with build pipelines signing in without stored secrets.",
 "Cursor coding projects, build pipelines, Yak's repository automation, Ark's audit-log reads.",
 "Code and pipeline changes across the organisation's repositories, including the platform repository that provisions every customer server. A supply-chain path into every customer.",
 "Offboarding, compromise. 90-day expiry on personal tokens and 12-month App keys are proposed.",
 "Overlap (add a second App key, switch, delete the old), moving to short-lived App tokens that expire within an hour.",
 {"github":4,"agents":3,"bw_sm":2.5,"openbao":1},
 "GitHub credentials are the tokens and app keys that let people, agents and pipelines read and change Arc Forge's code. Because the platform repository builds every customer server, a stolen one is a path into all of them.",
 ["Issued and revoked at GitHub.",
  "Today, agents and Cursor coding projects hold personal access tokens.",
  "The plan moves automation to a GitHub App whose tokens expire after one hour.",
  "Build pipelines then sign in to OpenBao with their own identity, so no long-lived secret is stored in them.",
  "A stolen organisation token was the cause of a real public supply-chain attack on a security scanner.",
  "Audit-log access, which proves an old token is unused before revoking it, depends on the GitHub Enterprise plan."])
row("S14","S14 — Linode access tokens","Linode access tokens","Critical",4,
 "An agent's read-only token today; Samuel's own account sign-in. Planned: per-job tokens with expiry in OpenBao.",
 "OpenTofu's Linode provider, inventory reads, firewall management.",
 "Account-wide, because Linode tokens cannot be limited to one server. Read gives the full inventory; write can power off, rebuild, open the console on, or delete any customer server.",
 "Offboarding, compromise. 90-day expiry proposed.",
 "Overlap: create new, switch, revoke old. Zero downtime.",
 {"linode":4,"agents":3,"openbao":1},
 "Linode access tokens are the keys to the hosting account's control panel interface. They cannot be narrowed to one server, so even a read-only token sees every customer server.",
 ["Issued and revoked in Linode's Cloud Manager.",
  "An agent currently holds a read-only token for inventory.",
  "A write-scoped token could rebuild or delete any customer server, so write scopes are kept to named jobs.",
  "Linode has no short-lived credential engine, so tokens are stored and rotated on a schedule.",
  "Planned: per-job tokens with expiry, kept in OpenBao, with a reminder before expiry."])
row("S11","S11 — Bitwarden Secrets Manager machine tokens","Bitwarden Secrets Manager machine tokens","Critical",5,
 "Bitwarden Secrets Manager, through scoped machine tokens used at deploy and rotation time by operator and agent scripts on the gateway. Proposal, not approved: one machine account per job and per customer. Narrowed to bootstrap only once OpenBao is live.",
 "Operator and agent scripts on the gateway, which fetch a secret and install it as a protected file on the target host. No running service uses it.",
 "Read, or write, of every secret in the projects that machine token can see. One all-projects token would mean every customer.",
 "Offboarding, server rebuild, compromise. 90-day expiry proposed.",
 "Overlap: add a second token, swap, revoke the first. Zero downtime.",
 {"bw_sm":3,"agents":2.9,"openbao":1},
 "Bitwarden Secrets Manager machine tokens are the first secret a script needs to fetch other secrets for machines, sometimes called secret zero. Today they are used only at deploy and rotation time, and their reach is exactly the projects each token can read.",
 ["Live today: Bitwarden Secrets Manager is the machine source for secrets that services need.",
  "Scripts run from the gateway fetch a secret with a scoped machine token and install it as a protected file on the host.",
  "No running service reads Secrets Manager at runtime; services read only their protected file.",
  "Changing a secret means updating Secrets Manager, rewriting the file and restarting the service.",
  "Proposal, not approved: one machine account per job and per customer, each token with an expiry date.",
  "The one documented per-customer machine account was retired on 12 October 2026, along with its runtime file.",
  "Recurring automation uses machine tokens and never reads a person's vault.",
  "Once OpenBao is the machine source, these shrink to bootstrap and break-glass use."])
row("S4","S4 — Cloudflare scoped tokens","Cloudflare scoped tokens","High",6,
 "Bitwarden password manager items and protected files on workstations today. Interim: one Bitwarden Secrets Manager project per scope. Planned: OpenBao, minted by a scheduled job.",
 "Deploy jobs, the Workers deploy tool, per-customer provisioning, tracing.",
 "Whatever its policy allows. A real test token turned out to be account-wide sign-in, tunnel and Workers write. The old domain-record token can redirect any customer's domain.",
 "Scope change (mint new, never widen in place), offboarding, compromise. 90-day expiry for deploy tokens, 30 days or less for temporary ones.",
 "Overlap: mint new, deliver, prove, revoke old. Zero downtime.",
 {"cloudflare":4,"bw_pm":3,"workstation":3,"bw_sm":2.5,"agents":2.9,"openbao":1},
 "Cloudflare scoped tokens are narrower children minted from the master token for one job, such as deploying Workers or managing domain records. They are only as safe as their policy, which has been wider than its notes before.",
 ["Minted from the master token and revoked at Cloudflare.",
  "One real token's notes said login test; its policy was account-wide sign-in, tunnel and Workers write.",
  "The old no-expiry domain-record token covers every domain and is first in line to be replaced.",
  "A scope change means minting a new token, so no old copy silently gains access.",
  "Agents should only ever hold a minted, scoped, expiring token for one task.",
  "Planned: a scheduled job mints, stores in OpenBao and revokes the old one after a health check."])
row("S10","S10 — OpenTofu state secrets","OpenTofu state secrets","High",7,
 "OpenTofu state files, location and encryption to confirm. Interim (decided): one encrypted state per customer, passphrase in Bitwarden Secrets Manager. Planned: an OpenBao encryption key per state.",
 "OpenTofu runs by Yak and the build pipeline, and Rig's platform modules.",
 "State keeps plain copies of any secret a provider returns. One unencrypted shared state would hold every customer's secrets in one file.",
 "Offboarding of anyone who runs OpenTofu, compromise of a state file (then rotate the secrets inside it too). 12-month key rotation proposed.",
 "Re-key and re-encrypt: add the new key, re-encrypt, remove the old. Zero downtime.",
 {"tofu":3,"cloudflare":2.9,"bw_sm":2.5,"openbao":1},
 "OpenTofu state is the record of everything the infrastructure code has built, and it can contain copies of the secrets those resources returned. Its encryption key is therefore as sensitive as everything inside it.",
 ["Holds plain copies of secrets such as tunnel tokens and generated passwords.",
  "Where state is stored and whether it is encrypted is still being confirmed.",
  "The vendor map records state in Cloudflare R2 storage, so Cloudflare shows a question mark here.",
  "Decided: one state per customer, so one customer's state never holds another's secrets.",
  "Each state gets its own encryption passphrase, held in Bitwarden Secrets Manager for now.",
  "Planned: OpenBao holds one encryption key per state."])
row("S9","S9 — age encryption keys","age encryption keys","High",8,
 "Platform secret files today: encrypted with SOPS to the YubiKey recipients. Interim (decided): a private key generated on each server that never leaves it. A cross-customer operator recovery key in Bitwarden is still a pending decision.",
 "Start-up and deploy-time decryption on that server.",
 "Decrypts everything ever encrypted to it, including old copies in git history. A leak means rotating the secrets it protected, not just the key.",
 "Server rebuild (new server, new key). Server compromise, which also rotates every secret it protected. Recovery key every 12 months, if adopted.",
 "Re-key and re-encrypt. On compromise, also overlap or cutover each protected secret.",
 {"yubikey":3,"server":2.5,"bw_pm":1},
 "age keys are the small encryption keys that lock secret files in git so only the intended server or person can open them. Losing one exposes every file ever locked to it, including old versions.",
 ["Today the platform's secret files are locked to three YubiKey hardware keys.",
  "The decided interim gives each customer server its own key, made on the server and never copied off.",
  "One server, one key, one customer: a leak stays inside one customer.",
  "A server rebuild issues a new key rather than copying the old one.",
  "An offline operator recovery key would be the one cross-customer key, held as break-glass only. Not yet decided.",
  "Retires as the delivery method once OpenBao delivers secrets; may stay for offline backups."])
row("S1","S1 — Secure Shell (SSH) user keys","Secure Shell user keys","High",9,
 "Private keys in Samuel's Bitwarden SSH agent, unlocked by YubiKey. Public halves trusted on each server. Planned: an OpenBao certificate authority signing short-lived certificates.",
 "Samuel, interactively. A non-root deploy user for automation.",
 "Administrator access to the servers that trust the key. A shared key makes logs unattributable and revocation all-or-nothing.",
 "Offboarding, device loss, compromise. Proposed 12 months per person key, 6 months for the deploy key.",
 "Overlap: add the new key, prove it in a separate session, then remove the old. Zero downtime.",
 {"server":4,"bw_pm":3,"yubikey":2,"openbao":1},
 "Secure Shell user keys are the private keys people and deploy jobs use to log in to servers as administrators. They are revoked by removing their public half from each server that trusts it.",
 ["Every key is now held in Samuel's Bitwarden vault and unlocked by YubiKey.",
  "Revocation happens on each server, by removing the key from its trusted list.",
  "The shared deploy key that had root on the monitoring server has been split off to a non-root deploy user.",
  "Retired key backup files on that server were deleted; the register keeps their fingerprints as history.",
  "Admin access comes over the Tailscale network only, with the Linode console as break-glass.",
  "Planned: short-lived certificates from OpenBao, 8 to 24 hours for people and 1 hour for deploy jobs, so expiry does the revoking."])
row("S13","S13 — Tailscale credentials","Tailscale credentials","High",10,
 "Node keys on each server. Single-use joining keys, which may ride in first-boot server data and die on first use. Planned: the sign-in client secret in OpenBao.",
 "Provisioning a new server, the Tailscale service on every server, admin interface use.",
 "A reusable joining key can add rogue machines to the management network with that key's tags. A broad sign-in client can mint keys for any tag.",
 "Server removal at decommission, offboarding. Joining keys single-use and under a day; sign-in client every 12 months.",
 "Short-lived joining keys; overlap for the sign-in client; re-issue identity for each server.",
 {"tailscale":4,"server":3,"linode":2.5,"openbao":1},
 "Tailscale credentials are the joining keys, machine keys and sign-in clients that admit machines to the private management network. Whoever can mint them can add a machine that admins trust.",
 ["Issued and revoked in Tailscale's admin console.",
  "Each server holds its own machine key, which does not expire by default.",
  "Joining keys are single-use, tagged and live under a day.",
  "That joining key is the only secret allowed in Linode's first-boot server data, because it is dead after use.",
  "Tags keep each customer server apart, and access rules deny customer-to-customer traffic.",
  "Rebuilding a server issues a new machine identity and removes the old one."])
row("S15","S15 — Monitoring credentials","Monitoring credentials","High",11,
 "Grafana Cloud push tokens on servers, location to confirm. Interim: one push token per server, service accounts in Bitwarden Secrets Manager. Wazuh keys are planned, not deployed.",
 "The log collector on every server, alerting jobs, and later Wazuh agents and manager.",
 "A push token can inject or poison one stack's logs. A read token can read every customer's logs. A Wazuh admin could read all endpoint data and silence detections.",
 "Server decommission (revoke that server's push token), offboarding. Proposed 12 months for Grafana tokens, 6 months for admin users.",
 "Overlap for Grafana Cloud tokens; re-issue identity for Wazuh agents; cutover for internal users.",
 {"grafanacloud":4,"server":2.9,"bw_sm":2.5,"openbao":1},
 "Monitoring credentials are the tokens servers use to send logs to Grafana Cloud, and later to register with Wazuh. Read access can cross customers, and write access can hide an attack.",
 ["Grafana Cloud issues the tokens; it is still being tested as the central log store.",
  "Where today's push tokens sit on each server is still being confirmed.",
  "Target: one push token per server, so a decommissioned server is cut off alone.",
  "Whether one customer's tokens can see another's logs is an open question.",
  "Wazuh is planned and not deployed, so its enrolment password and agent keys are planned holders only."])
row("S6","S6 — R2 storage keys","R2 storage keys","Medium",12,
 "Derived from a Cloudflare token and held on the server that runs backups. Planned: short-lived R2 credentials minted on demand.",
 "Backup and state sync jobs.",
 "Read and write on the storage buckets in scope: customer backups, and perhaps state files that themselves contain secrets.",
 "Offboarding, compromise. 90 days for long-lived parent tokens.",
 "Overlap (mint a new token, so a new key pair), or an in-place roll that keeps the key name; later short-lived.",
 {"cloudflare":4,"server":3,"openbao":1},
 "R2 storage keys are the access key pairs for Cloudflare's file storage, derived from a Cloudflare token. They should be limited to one customer's bucket.",
 ["Issued from a Cloudflare token and revoked at Cloudflare.",
  "Should be one bucket per customer with a key scoped to it, never one key every server shares.",
  "Its secret half is a fingerprint of the token value, so the register must fingerprint it differently.",
  "Planned: short-lived credentials minted on demand, so long-lived parents stay off customer servers."])
row("S8","S8 — Customer app secrets","Customer app secrets","Medium",13,
 "Configuration files on each customer server today. Interim: encrypted per server and read through OpenClaw secret references. Planned: OpenBao per customer.",
 "The OpenClaw gateway on that customer's server.",
 "Spend on the provider account, impersonating the customer's bot on its chat channels, data taken out through integrations. Cross-customer only if one provider key is shared.",
 "Provider event, customer request, compromise. Default 6 months.",
 "Overlap where the provider allows two keys, which most model providers do. Zero downtime.",
 {"providers":4,"server":3,"sops":2.5,"openbao":1},
 "Customer app secrets are the model provider keys, chat channel bot tokens and integration keys a customer's agent uses. Each belongs to one customer and is revoked at the provider that issued it.",
 ["Issued by model and channel providers such as xAI, Anthropic, OpenAI, Google Gemini and Telegram.",
  "Each server's full list is still being inventoried.",
  "If any provider key is shared across customers, that is a cross-customer risk to remove.",
  "OpenClaw reads them through secret references, and its audit check confirms none sit in plain text.",
  "Most model providers allow two live keys, so rotation causes no downtime."])
row("S5","S5 — Cloudflare Tunnel tokens","Cloudflare Tunnel tokens","Medium",14,
 "On the customer server, and in OpenTofu state if the tunnel is created by code. Interim: encrypted to that server's key. Planned: OpenBao per customer.",
 "The tunnel connector on the customer server.",
 "Anyone holding it can run a connector for that tunnel, so serve or intercept that one customer's web traffic.",
 "Every 12 months and every server move; on compromise, also force-disconnect live connectors.",
 "In-place roll: rotate at Cloudflare, deliver, restart the connector. Brief restart.",
 {"cloudflare":4,"server":3,"tofu":2.9,"sops":2.5,"openbao":1},
 "A Cloudflare Tunnel token lets a server connect outward to Cloudflare and receive one customer's web traffic without opening any inbound port. It is one per customer.",
 ["One tunnel and one token per customer, so a leak stays with one customer.",
  "Rotation stops new connections only; a stolen token's live connections must also be disconnected.",
  "There is no overlap option, so rotation means a planned restart.",
  "Whether OpenTofu state holds a copy depends on how the tunnel is created, still to confirm."])
row("S7","S7 — Customer gateway credentials","Customer gateway credentials","Medium",15,
 "A root-only file on the customer server today. Interim (decided): encrypted to that server's key in that customer's state path. Planned: OpenBao per customer.",
 "The customer's staff reaching their gateway, behind Cloudflare Access sign-in with multi-factor authentication.",
 "Control of that customer's agent gateway (tools, channels, data), limited by the Access sign-in in front of it. Must never unlock another customer.",
 "Every 6 months and every server move; customer staff change; compromise.",
 "Single-secret cutover: set new, reload, staff log in again. Brief re-login.",
 {"server":4,"sops":2.5,"tofu":2.5,"cloudflare":2,"openbao":1},
 "Customer gateway credentials are the token or password that opens one customer's OpenClaw gateway. Cloudflare Access sign-in stands in front of it as a second lock.",
 ["Checked on the customer's own server, so that is where it is changed.",
  "Cloudflare Access with multi-factor authentication guards it, so a leaked gateway password alone is not enough.",
  "Keycloak was chosen on 26 October 2026 (platform issue 175). Customer code is on main (pull request 171) and the box is not deployed. Staff code targets Google Cloud (pull request 391). Deploy record 385 is still open.",
  "Auth0 was ruled out for being closed source and holds nothing.",
  "Whether OpenClaw can accept two valid values during a change is still being tested."])
row("S16","S16 — Other server secrets","Other server secrets","Low",16,
 "On each server, not yet registered. Interim: encrypted per server and registered. Planned: OpenBao, including issued certificates.",
 "Services on that server.",
 "Per item and per server: a database password opens that service's data; an origin certificate can impersonate that server to Cloudflare. The customer WireGuard lane left with the old gateway (Deploy record 292). Tailscale is the mesh.",
 "Every server move, plus per item: certificates per their validity, database passwords every 6 months.",
 "Single-secret cutover, or overlap with two alternating database roles.",
 {"server":4,"cloudflare":4,"sops":2.5,"openbao":1},
 "Other server secrets are the local passwords, certificates and database passwords that belong to one server's own services. Each reaches only that server.",
 ["Includes local and administrator passwords, origin certificates and database passwords.",
  "The customer WireGuard lane left with the old gateway (Deploy record 292). Tailscale is the mesh.",
  "Cloudflare issues the origin certificates, so it is where they are revoked.",
  "All are re-issued, not copied, when a server moves.",
  "A payment webhook signing secret from Stripe may sit here too; to be confirmed."])
row("S2","S2 — Secure Shell (SSH) host keys","Secure Shell host keys","Low",17,
 "On each server. Planned: host certificates from OpenBao so clients never have to trust on first use.",
 "The server's login service and administrators' known-hosts lists.",
 "Impersonating the server to an administrator, only if the attacker also controls the network path. Low on the Tailscale network.",
 "Rebuild only; compromise.",
 "Re-issue identity: the new server generates fresh keys.",
 {"server":4,"openbao":1},
 "Secure Shell host keys prove a server's identity to administrators when they connect. They never leave the server and are replaced when it is rebuilt.",
 ["Generated on each server and never copied.",
  "A rebuild generates fresh ones and records the fingerprints.",
  "Mostly matters on public login ports, which are being closed.",
  "Planned: OpenBao host certificates remove the trust-on-first-use step."])

R.sort(key=lambda r:r["rank"])
WORDS={4:"Revoke here",3:"Holds",2.9:"Holds?",2.5:"Interim",2:"Guards",1:"Planned",0:""}
spec = {
 "view":"Who holds which key","chartKind":"heatmap","companionKind":"container","phoneFallback":"table",
 "legend":[{"value":4,"word":"Revoke here","meaning":"Issues the secret, or is where it is cut off. Revoke here, not only in a store."},
   {"value":3,"word":"Holds","meaning":"Holds a copy today."},
   {"value":2.9,"word":"Holds?","meaning":"May hold a copy; not yet confirmed. Draw dashed."},
   {"value":2.5,"word":"Interim","meaning":"Holds it in the interim design (decided or proposed), not today."},
   {"value":2,"word":"Guards","meaning":"Does not hold the secret but unlocks or stands in front of what does."},
   {"value":1,"word":"Planned","meaning":"Planned holder at a later stage; not live."},
   {"value":0,"word":"","meaning":"No role."}],
 "cols":[{"id":c[0],"label":c[1],"mapId":c[2],"planned":c[0]=="openbao"} for c in COLS],
 "rows":[{k:r[k] for k in ("id","label","name","tier","rank","layer","store","usedBy","blastRadius","rotationTrigger","rotationPattern","cells","popup")} for r in R],
 "tiers":[{"id":"Critical","def":"Account-wide or every customer"},{"id":"High","def":"Can cross customers if mis-scoped"},
          {"id":"Medium","def":"One customer"},{"id":"Low","def":"One server's own services"}],
}
import os
HERE = os.path.dirname(os.path.abspath(__file__))
json.dump(spec, open(os.path.join(HERE, "key-holder-view.json"), "w"), indent=1, ensure_ascii=False)
# markdown table
md=["| Rank | Secret class | Where it's held / store | Who or what can use it | Scope / blast radius if leaked | Rotation trigger and pattern | Risk tier |","|---|---|---|---|---|---|---|"]
for r in R:
    md.append("| %d | **%s** | %s | %s | %s | %s<br>*Pattern:* %s | %s |"%(r["rank"],r["label"],r["store"],r["usedBy"],r["blastRadius"],r["rotationTrigger"],r["rotationPattern"],r["tier"]))
open(os.path.join(HERE, "_table.md"), "w").write("\n".join(md))
# matrix preview
hdr="| Class | "+" | ".join(c[1] for c in COLS)+" |"
mx=[hdr,"|"+"---|"*(len(COLS)+1)]
for r in R: mx.append("| "+r["id"]+" | "+" | ".join(WORDS[v] for v in r["cells"])+" |")
open(os.path.join(HERE, "_matrix.md"), "w").write("\n".join(mx))
dl=[]
for r in R:
    p=r["popup"]; dl.append("**%s** — %s\n%s\n"%(p["t"],p["d"],"\n".join("- "+f for f in p["x"])))
open(os.path.join(HERE, "_popups.md"), "w").write("\n".join(dl))
print(len(R))
# assemble the full spec from the template so every section stays in sync
tpl=open(os.path.join(HERE, "key-holder-view.template.md")).read()
J=json.dumps(spec, indent=1, ensure_ascii=False)
json.loads(J)
out=(tpl.replace("{{TABLE}}","\n".join(md)).replace("{{MATRIX}}","\n".join(mx))
        .replace("{{JSON}}",J).replace("{{POPUPS}}","\n".join(dl)))
assert "{{" not in out
open(os.path.join(HERE, "key-holder-view.md"), "w").write(out)
for f in ("_table.md", "_matrix.md", "_popups.md"):
    try: os.remove(os.path.join(HERE, f))
    except FileNotFoundError: pass
print("wrote key-holder-view.md and key-holder-view.json")
