/* Provider connection map (the hero), the cost toggle, what each system costs, and the scaling model.
   Loads after the main page script and before kit/explainer.js. Reads window.VL_V, VL_LOGOS, VL_S and adds to window.EX.
   Money facts: the supplier register (invoices) for what we pay now, vendor pricing pages for the unit prices in the model.
   A guess is marked "guess" in its pop-up and on the figure. Tokens only: every colour is a kit class. */
(function () {
  'use strict';
  var V = window.VL_V, L = window.VL_LOGOS, S = window.VL_S, EX = window.EX, D = window.ExDraw;
  var by = {}; V.forEach(function (v) { by[v.id] = v; });
  function esc(s) { return D.esc(s); }
  function src(k) { var s = S[k]; if (!s) throw new Error('no source ' + k); return s[0] + (s[1] ? ' [' + s[1] + ']' : ''); }
  function money(a, per) { return 'A$' + Math.round(a).toLocaleString('en-AU') + (per || ''); }

  /* ---------- exchange rate: an assumption, not a quote ---------- */
  var FX = 1.52; // A$ per US$1, 27 October 2026, rounded. Marked as a guess everywhere it is used.
  function usd(x) { return x * FX; }

  /* ---------- what we pay now, A$ a month, from the supplier register and invoices (vendors.js acct lines) ----------
     fixed: 'platform' = keeps the platform running; 'tools' = subscriptions people use; 'business' = the company.
     st: 'live' (billed now) or 'plan' (approved, not billed yet). guess: true when the number is an estimate. */
  var COST = [
    { id: 'linode', a: 348, k: 'platform', st: 'live', plan: 'About 12 small boxes, billed on the 1st', src: ['vps', 'sup'], note: 'Hand-built boxes are being deleted and rebuilt from code (platform issue 199), so this line should fall before customers are added.' },
    { id: 'replit', a: 173.87, k: 'tools', st: 'live', plan: 'Two charges; hosts arcforge.au and the Flow and Field apps', src: ['sup'] },
    { id: 'xai', a: 435.04, k: 'tools', st: 'live', plan: 'SuperGrok Heavy, the top plan', src: ['sup'] },
    { id: 'anthropic', a: 309.09, k: 'tools', st: 'live', plan: 'Claude Max 20x; the desktop app is billed under it', src: ['sup'] },
    { id: 'openai', a: 158, k: 'tools', st: 'live', plan: 'ChatGPT plan A$140.91 plus about A$17 of API top-ups', src: ['sup'], guess: true },
    { id: 'bitwarden', a: 105.52, k: 'platform', st: 'live', plan: 'September invoice; August was A$47.45, reason not found', src: ['sam', 'ark11'] },
    { id: 'github', a: 60, k: 'platform', st: 'live', plan: 'Enterprise, 2 of 50 seats, kept at renewal', src: ['sup', 'p.github'], guess: true },
    { id: 'clickup', a: 61, k: 'business', st: 'unverified', plan: 'Retired from use. September invoice only. Final billing unverified.', src: ['sup'] },
    { id: 'workspace', a: 59.41, k: 'platform', st: 'live', plan: 'Google Workspace; seat count unconfirmed', src: ['vps', 'ws', 'p.workspace'] },
    { id: 'telstra', a: 50, k: 'business', st: 'live', plan: 'Phone and internet', src: ['sup'], guess: true },
    { id: 'xero', a: 35, k: 'business', st: 'live', plan: 'Accounting', src: ['sup'], guess: true },
    { id: 'bizcover', a: 28, k: 'business', st: 'live', plan: 'Insurance', src: ['sup'], guess: true },
    { id: 'tailscale', a: usd(18), k: 'platform', st: 'live', plan: 'Premium, 1 seat, US$18 a month, billed on the 8th', src: ['net', 'p.tailscale'], fx: true },
    { id: 'azure', a: 23, k: 'platform', st: 'live', plan: 'Three subscriptions; the enterprise canary is A$0 so far', src: ['oce'], guess: true },
    { id: 'ventraip', a: 9, k: 'platform', st: 'live', plan: 'Domain name registration', src: ['sup'], guess: true },
    { id: 'cloudflare', a: 7, k: 'platform', st: 'live', plan: 'R2 storage is the only paid product; Access is on the free plan', src: ['sup', 'p.r2', 'p.cfzt'], guess: true },
    { id: 'stripe', a: 5, k: 'business', st: 'live', plan: 'Fees on the payments taken', src: ['rig'], guess: true },
    { id: 'grafanacloud', a: usd(19), k: 'platform', st: 'plan', plan: 'Pro Pay As You Go from 3 November 2026: US$19 plus usage, estimate US$19 to 60', src: ['rig', 'p.grafana'], fx: true },
    { id: 'wazuh', a: usd(40), k: 'platform', st: 'plan', plan: 'wazuh-1 on Vultr, vc2-4c-8gb, US$40 a month plus backups', src: ['siem', 'p.vultr'], fx: true },
    { id: 'keycloak', a: usd(34), k: 'platform', st: 'plan', plan: 'Staff box on Vultr about US$10, customer box on Linode 4 GB US$24', src: ['idrev', 'p.akamai-cpu'], fx: true },
    { id: 'openbao', a: 17, k: 'platform', st: 'plan', plan: 'One small Linode', src: ['bao'] }
  ];
  var KIND = { platform: 'Keeps the platform running', tools: 'Subscriptions people use', business: 'Runs the company' };
  function sum(list) { return list.reduce(function (s, c) { return s + c.a; }, 0); }
  var liveCost = COST.filter(function (c) { return c.st === 'live' || c.st === 'unverified'; });
  var planCost = COST.filter(function (c) { return c.st === 'plan'; });
  var costBy = {}; COST.forEach(function (c) { costBy[c.id] = c; });
  var NM = { bitwarden: 'Bitwarden', anthropic: 'Anthropic', openai: 'OpenAI', gemini: 'Google Gemini', azure: 'Azure', workspace: 'Google Workspace', xai: 'xAI (Grok)' };
  function nm(id) { return NM[id] || window.VL_field(by[id].n).replace(/\s*\(.*\)$/, ''); }

  COST.forEach(function (c) {
    var v = by[c.id];
    if (c.st === 'unverified') {
      EX['m.' + c.id] = { t: v.n + ' cost', l: 'Historical estimate', d: c.plan, x: ['The estimate retains ' + money(c.a) + ' until final billing is confirmed.'] };
      return;
    }
    var x = [
      'What we pay: ' + money(c.a, ' a month') + (c.st === 'plan' ? ' once it is live (approved, not billed yet)' : '') + '.',
      'Plan: ' + c.plan + '.',
      'Kind of cost: ' + KIND[c.k] + '.'
    ];
    if (c.fx) x.push('Converted from United States dollars at US$1 = A$' + FX + '. The rate is an assumption, not a quote.');
    if (c.guess) x.push('The number is an estimate from the register, not an exact invoice line. Guess.');
    if (c.note) x.push(c.note);
    x.push('Share of the live monthly total: ' + (c.st === 'live' ? Math.round(100 * c.a / sum(liveCost)) + '%' : 'not billed yet') + '.');
    x.push('Sources: ' + c.src.map(src).join('; ') + '.');
    EX['m.' + c.id] = { t: v.n + ' cost', l: 'Money · ' + (c.st === 'live' ? 'billed now' : 'approved, not billed yet'), d: v.d, x: x };
  });
  EX['m.total'] = { t: 'Monthly estimate', l: 'Money', d: 'The estimate retains the historical A$61 ClickUp charge until billing is confirmed.', x: [
    'Estimated total: ' + money(sum(liveCost), ' a month') + ' across ' + liveCost.length + ' vendors.',
    'Approved and not yet billed: ' + money(sum(planCost), ' a month') + ' more, for Grafana Cloud Pro, Wazuh, Keycloak and OpenBao.',
    'Keeps the platform running: ' + money(sum(liveCost.filter(function (c) { return c.k === 'platform'; })), ' a month') + '.',
    'Subscriptions people use (Claude, Grok, ChatGPT, Replit): ' + money(sum(liveCost.filter(function (c) { return c.k === 'tools'; })), ' a month') + '. These do not grow with customers.',
    'Runs the company (Xero, Telstra, BizCover, Stripe fees): ' + money(sum(liveCost.filter(function (c) { return c.k === 'business'; })), ' a month') + '.',
    'Model calls for customers are not in this total: today each agent uses the plan it was given, and a per-customer model bill is not recorded.',
    'Sources: ' + src('sup') + '; ' + src('vps') + '.'
  ] };
  EX['m.kind.platform'] = { t: KIND.platform, l: 'Kind of cost', d: 'Platform costs are the hosts, network, sign-in, secrets, code and monitoring bills that the service cannot run without.', x: ['Linode is the largest line. It falls as hand-built boxes are deleted.', 'Bitwarden, GitHub and Google Workspace are per-seat bills, so they grow with staff, not with customers.', 'Cloudflare, Tailscale and Grafana Cloud have free allowances that a growing customer count will cross. The scaling model marks those steps.', 'Source: ' + src('sup') + '.'] };
  EX['m.kind.tools'] = { t: KIND.tools, l: 'Kind of cost', d: 'Tool subscriptions are the plans Samuel and the agents use to build the platform.', x: ['Grok, Claude and ChatGPT plans together are ' + money(sum(liveCost.filter(function (c) { return c.k === 'tools' && c.id !== 'replit'; })), ' a month') + '.', 'Replit hosts arcforge.au and the Flow and Field apps.', 'None of these grow with the customer count.', 'Source: ' + src('sup') + '.'] };
  EX['m.kind.business'] = { t: KIND.business, l: 'Kind of cost', d: 'Company costs are the bills every small business pays: books, phone, insurance and payment fees.', x: ['Stripe fees grow with payments taken, so they grow with revenue, not with hosts.', 'Source: ' + src('sup') + '.'] };
  EX['m.fx'] = { t: 'Exchange rate', l: 'Assumption', d: 'The exchange rate turns United States dollar prices into Australian dollars.', x: ['Used: US$1 = A$' + FX + ', rounded, 27 October 2026.', 'It is an assumption, not a quote. A 10% move in the dollar moves every converted line by 10%.', 'Lines converted with it say so in their pop-up.'] };

  /* ---------- the hero: providers as a circuit board, with every provider-to-provider link ----------
     Each node: a vendor id (logo from VL_LOGOS) with an angle and ring. ring 1 = core, ring 2 = around it. off = planned (dashed). */
  var NODES = [
    { id: 'linode', ring: 1, a: 180 }, { id: 'cloudflare', ring: 1, a: 300 }, { id: 'tailscale', ring: 1, a: 225 },
    { id: 'github', ring: 1, a: 0 }, { id: 'workspace', ring: 1, a: 90 }, { id: 'bitwarden', ring: 1, a: 135 },
    { id: 'grafanacloud', ring: 1, a: 45 }, { id: 'vultr', ring: 1, a: 270 },
    { id: 'ventraip', ring: 2, a: 318 }, { id: 'replit', ring: 2, a: 292 }, { id: 'yubico', ring: 2, a: 112 },
    { id: 'keycloak', ring: 2, a: 250, off: true }, { id: 'openbao', ring: 2, a: 205, off: true }, { id: 'wazuh', ring: 2, a: 270, off: true },
    { id: 'anthropic', ring: 2, a: 340 }, { id: 'xai', ring: 2, a: 357 }, { id: 'openai', ring: 2, a: 14 }, { id: 'gemini', ring: 2, a: 31 },
    { id: 'sentry', ring: 2, a: 60 }, { id: 'telegram', ring: 2, a: 88 }, { id: 'cursor', ring: 2, a: 124 }, { id: 'azure', ring: 2, a: 143 },
    { id: 'stripe', ring: 2, a: 161 }, { id: 'xero', ring: 2, a: 228 }
  ];
  /* Links between providers. from, to: node ids or 'core'. l: what moves. key: the one red path. off: planned. ex: pop-up. */
  var LINKS = [
    { from: 'github', to: 'core', l: 'merge = deploy', key: true, id: 'deploy', ex: 'hl.deploy' },
    { from: 'core', to: 'linode', l: 'OpenTofu builds boxes', key: true, id: 'build', ex: 'hl.build' },
    { from: 'linode', to: 'core', l: 'hosts the forge server', ex: 'hl.hosts' },
    { from: 'cursor', to: 'github', l: 'agents push code', ex: 'hl.push' },
    { from: 'ventraip', to: 'cloudflare', l: 'name servers', ex: 'hl.ns' },
    { from: 'cloudflare', to: 'core', l: 'tunnels, Access, R2', id: 'edge', ex: 'hl.edge' },
    { from: 'cloudflare', to: 'replit', l: 'arcforge.au', ex: 'hl.site' },
    { from: 'tailscale', to: 'core', l: 'private network', id: 'net', ex: 'hl.net' },
    { from: 'workspace', to: 'tailscale', l: 'sign-in', ex: 'hl.sso' },
    { from: 'workspace', to: 'grafanacloud', l: 'sign-in', ex: 'hl.sso' },
    { from: 'workspace', to: 'linode', l: 'sign-in today', ex: 'hl.sso' },
    { from: 'yubico', to: 'workspace', l: 'passkey', ex: 'hl.key' },
    { from: 'yubico', to: 'bitwarden', l: 'hardware key', ex: 'hl.key' },
    { from: 'bitwarden', to: 'core', l: 'deploy-time secrets', dashed: true, ex: 'hl.bwsm' },
    { from: 'core', to: 'grafanacloud', l: 'metrics and logs', id: 'mon', ex: 'hl.mon' },
    { from: 'core', to: 'sentry', l: 'error reports', ex: 'hl.sentry' },
    { from: 'vultr', to: 'wazuh', l: 'hosts', off: true, ex: 'hl.wazuh' },
    { from: 'wazuh', to: 'grafanacloud', l: 'alerts', off: true, ex: 'hl.wazuh' },
    { from: 'vultr', to: 'keycloak', l: 'staff box', off: true, ex: 'hl.kc' },
    { from: 'linode', to: 'keycloak', l: 'customer box', off: true, ex: 'hl.kc' },
    { from: 'keycloak', to: 'openbao', l: 'staff sign-in', off: true, ex: 'hl.bao' },
    { from: 'openbao', to: 'core', l: 'machine secrets', off: true, ex: 'hl.bao' },
    { from: 'core', to: 'anthropic', l: 'model calls', id: 'm1', ex: 'hl.models' },
    { from: 'core', to: 'xai', l: 'model calls', ex: 'hl.models' },
    { from: 'core', to: 'openai', l: 'model calls', ex: 'hl.models' },
    { from: 'core', to: 'gemini', l: 'model calls', ex: 'hl.models' },
    { from: 'telegram', to: 'core', l: 'chat channel', ex: 'hl.chat' },
    { from: 'azure', to: 'core', l: 'enterprise canary', ex: 'hl.azure' },
    { from: 'stripe', to: 'core', l: 'customer billing', ex: 'hl.stripe' },
    { from: 'stripe', to: 'xero', l: 'payouts to the books', ex: 'hl.xero' }
  ];
  var HL = {
    'hl.deploy': ['Merge is the deploy', 'Link · live', 'A merged pull request on GitHub is the only way a change reaches a box.', ['The self-hosted runner on prod-forge-gateway picks up the merge and runs OpenTofu and Ansible.', 'No person applies a change by hand. That is the one-owner rule.', 'Agents (Cursor, Claude, Codex) open the pull requests; Samuel or a thread merges them.', 'This is the red path on the map: it carries every change.', 'Source: ' + src('plt') + '.']],
    'hl.build': ['OpenTofu builds the boxes', 'Link · live', 'OpenTofu on the forge server creates and changes every Linode and Vultr box from code.', ['State is encrypted and kept in Cloudflare R2.', 'Hand-built boxes are a red flag and are being deleted (platform issue 199).', 'Each box gets one job, one tailnet tag and its secrets at deploy time.', 'Source: ' + src('pr100') + '.']],
    'hl.hosts': ['Linode hosts the forge server', 'Link · live', 'The forge server, prod-forge-gateway, is a Linode in Sydney.', ['It holds the provider write keys, so it is Tier 1 on the security map.', 'A fresh forge server is built from code before customer data moves (platform issue 150).', 'Source: ' + src('vps') + '.']],
    'hl.push': ['Agents push code', 'Link · live', 'Cursor, Claude Code and other agents write code and open pull requests on GitHub.', ['Standing Cursor OAuth grants were cut on 26 October 2026.', 'GitHub is the sync point between the agent systems.', 'Source: ' + src('sup') + '.']],
    'hl.ns': ['Name servers', 'Link · live', 'VentraIP registers arcforge.au and points its name servers at Cloudflare.', ['The registrar can move the domain, which is Google’s recovery path, so it is Tier 0 on the security map.', 'VentraIP has no hardware key option; it keeps a code app.', 'Source: ' + src('sup') + '.']],
    'hl.edge': ['Tunnels, Access and R2', 'Link · live', 'Cloudflare fronts every gateway with a tunnel and an Access sign-in gate, and holds backups and state in R2.', ['No customer box has a public port: traffic enters through the tunnel.', 'R2 is the only paid Cloudflare product today, about A$7 a month.', 'The docs site (docs.arcforge.au) is R2 plus a Worker, on the free tier.', 'Source: ' + src('sup') + '.']],
    'hl.site': ['arcforge.au', 'Link · live', 'The public website runs on Replit behind Cloudflare domain names.', ['Replit also hosts the Flow and Field apps and their PostgreSQL.', 'Source: ' + src('sup') + '.']],
    'hl.net': ['Private network', 'Link · live', 'Tailscale joins every box and workstation into one private network, the tailnet.', ['Each box carries one tag; grants say which tag reaches which port.', 'Premium plan: 50 tagged devices are included, then US$1 a device a month.', 'Tailscale SSH is off on every host; OpenSSH over the tailnet is the one door.', 'Source: ' + src('net') + '; ' + src('p.tailscale') + '.']],
    'hl.sso': ['Sign-in through Google', 'Link · live', 'Google Workspace samuel@ signs in to Tailscale, Grafana Cloud and the Linode console with a security key only.', ['Planned: Linode moves to the staff Keycloak by SAML (platform issue 182).', 'identity@ is the Tier 0 Super admin and stays off these tools.', 'Source: ' + src('ws') + '.']],
    'hl.key': ['Hardware keys', 'Link · live', 'Three YubiKeys are the second factor on Google, Bitwarden, GitHub and Cloudflare.', ['Only the Google and Bitwarden links are drawn; the GitHub and Cloudflare owner sign-ins use the same keys.', 'No backup codes, code apps or paper codes may skip the keys (Samuel, 26 October 2026).', 'One key goes offsite.', 'Source: ' + src('plt') + '.']],
    'hl.bwsm': ['Deploy-time secrets', 'Link · to retire', 'Bitwarden Secrets Manager still holds one item that deploy scripts pull.', ['Approved: move it into OpenBao, then retire Secrets Manager (platform issue 221).', 'Source: ' + src('ark11') + '.']],
    'hl.mon': ['Metrics and logs', 'Link · live', 'Every box sends metrics and logs to Grafana Cloud through Alloy.', ['Pro plan from 3 November 2026: 10,000 series and 50 GB of logs included, then usage.', 'Budget warning set at 15,000 series.', 'Source: ' + src('rig') + '; ' + src('p.grafana') + '.']],
    'hl.sentry': ['Error reports', 'Link · live', 'Applications send crash and error reports to Sentry.', ['Free plan.', 'Source: ' + src('sup') + '.']],
    'hl.wazuh': ['Wazuh on Vultr', 'Link · approved', 'wazuh-1 runs on Vultr in Sydney and sends security alerts to Grafana Cloud.', ['Approved 26 October 2026 (platform issue 185); build pending.', 'Its archive goes to Cloudflare R2 with a 365-day lock.', 'Source: ' + src('siem') + '.']],
    'hl.kc': ['Keycloak boxes', 'Link · planned', 'Two Keycloak boxes: staff on Vultr (identity account), customers on Linode.', ['Staff Keycloak signs staff into Linode and OpenBao with a YubiKey only.', 'Customer Keycloak is accounts.arcforge.au behind Cloudflare Access.', 'Source: ' + src('idrev') + '.']],
    'hl.bao': ['OpenBao', 'Link · approved', 'OpenBao hands machine secrets to boxes through the forge server; people sign in through the staff Keycloak.', ['Design approved 26 October 2026 (platform issue 193); build steps 219 to 221.', 'A box never calls OpenBao; the forge server fetches at deploy time.', 'Source: ' + src('bao193') + '.']],
    'hl.models': ['Model calls', 'Link · live', 'Agents call Anthropic, xAI, OpenAI and Google models, through ClawRouter where it is in place.', ['ClawRouter is the target router; LiteLLM is retired.', 'Today the bills are plans (Claude Max, SuperGrok, ChatGPT), not per-customer usage.', 'Source: ' + src('sup') + '.']],
    'hl.chat': ['Chat channel', 'Link · live', 'Telegram is a chat channel into OpenClaw agents.', ['Free.', 'Source: ' + src('tg') + '.']],
    'hl.azure': ['Enterprise canary', 'Link · live', 'Azure runs the OpenClaw Enterprise canary on Kubernetes, plus two small subscriptions.', ['About A$23 a month now; about A$237 a node when the canary runs.', 'Source: ' + src('oce') + '.']],
    'hl.stripe': ['Customer billing', 'Link · live', 'Stripe takes customer payments.', ['Fees about A$5 a month today.', 'Later: SAML sign-in through the staff Keycloak.', 'Source: ' + src('rig') + '.']],
    'hl.xero': ['Payouts to the books', 'Link · live', 'Stripe payouts land in Xero, the accounting system.', ['Source: ' + src('sup') + '.']]
  };
  Object.keys(HL).forEach(function (k) { var h = HL[k]; EX[k] = { t: h[0], l: h[1], d: h[2], x: h[3] }; });
  EX['hero.core'] = { t: 'Arc Forge platform', l: 'The centre', d: 'The platform is the forge server plus one gateway box per customer, all built from code.', x: [
    'The forge server (prod-forge-gateway) runs the deploys and holds the provider write keys.',
    'Each customer gets one Linode box, one tailnet tag, one Cloudflare tunnel and one Access gate.',
    'Every arrow on this map is a real link between two providers, or between a provider and the platform.',
    'The red path is the deploy path: a merge on GitHub becomes a box on Linode.',
    'Dashed plates and arrows are approved or planned, not built.',
    'Toggle the costs to see what each provider is paid a month or a year.',
    'Source: ' + src('plt') + '.'
  ] };
  EX['hero.toggle'] = { t: 'Cost toggle', l: 'Control', d: 'The cost toggle writes each provider’s bill under its plate.', x: ['A month is the register figure. A year is 12 times that.', 'A dashed plate shows the approved price it will cost once live.', 'A provider with no tag costs A$0 or is inside another bill.', 'Open any plate for the plan, the source and whether the number is a guess.'] };

  var heroMode = 'off';
  function heroDraw(el) {
    var W = 1280, H = 980, cx = 640, cy = 470, R = { 1: 240, 2: 400 }, P = {};
    NODES.forEach(function (nd) { var a = nd.a * Math.PI / 180; P[nd.id] = { x: cx + R[nd.ring] * Math.cos(a), y: cy + R[nd.ring] * Math.sin(a), r: nd.ring === 1 ? 32 : 26 }; });
    P.core = { x: cx, y: cy, r: 52 };
    var b = '';
    b += '<circle class="ex-ring ex-ring--safe" cx="' + cx + '" cy="' + cy + '" r="' + R[1] + '"/><circle class="ex-ring ex-ring--safe" cx="' + cx + '" cy="' + cy + '" r="' + R[2] + '"/>';
    var a1 = 330 * Math.PI / 180, a2 = 190 * Math.PI / 180;
    b += D.t(cx + (R[1] + 14) * Math.cos(a1), cy + (R[1] + 14) * Math.sin(a1), 'CORE PROVIDERS', 'ex-tm') + D.t(cx + (R[2] + 16) * Math.cos(a2), cy + (R[2] + 16) * Math.sin(a2) + 4, 'AROUND THEM', 'ex-tm', 'end');
    LINKS.forEach(function (lk) {
      var a = P[lk.from], z = P[lk.to], dx = z.x - a.x, dy = z.y - a.y, len = Math.sqrt(dx * dx + dy * dy), ux = dx / len, uy = dy / len;
      var x1 = a.x + ux * (a.r + 6), y1 = a.y + uy * (a.r + 6), x2 = z.x - ux * (z.r + 8), y2 = z.y - uy * (z.r + 8);
      // Two links in opposite directions between the same pair sit side by side, not on top of each other.
      var twin = LINKS.some(function (o) { return o.from === lk.to && o.to === lk.from; });
      if (twin) { x1 += -uy * 11; y1 += ux * 11; x2 += -uy * 11; y2 += ux * 11; }
      var core = lk.from === 'core' || lk.to === 'core', mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      // A link between two providers bows away from the centre, so it does not cross the core.
      var bend = core ? 0 : len > R[1] * 1.3 ? 0.42 : 0.16, px = -uy, py = ux;
      if ((mx - cx) * px + (my - cy) * py < 0) { px = -px; py = -py; }
      var qx = mx + px * len * bend, qy = my + py * len * bend;
      var d = bend ? 'M' + x1.toFixed(1) + ' ' + y1.toFixed(1) + 'Q' + qx.toFixed(1) + ' ' + qy.toFixed(1) + ' ' + x2.toFixed(1) + ' ' + y2.toFixed(1) : 'M' + x1.toFixed(1) + ' ' + y1.toFixed(1) + 'L' + x2.toFixed(1) + ' ' + y2.toFixed(1);
      // The label runs along the line, upright, a little above it.
      var lx = bend ? (x1 + 2 * qx + x2) / 4 : mx, ly = bend ? (y1 + 2 * qy + y2) / 4 : my, ang = Math.atan2(dy, dx) * 180 / Math.PI;
      if (ang > 90 || ang < -90) ang += 180;
      b += D.hit(lk.ex, D.arrow(d, { id: lk.id, tone: lk.key ? 'key' : lk.off ? 'off' : '', dashed: lk.dashed }) +
        '<text class="' + (lk.key ? 'ex-ta' : 'ex-tl') + '" x="' + lx.toFixed(1) + '" y="' + (ly - 5).toFixed(1) + '" text-anchor="middle" transform="rotate(' + ang.toFixed(1) + ' ' + lx.toFixed(1) + ' ' + ly.toFixed(1) + ')">' + esc(lk.l) + '</text>');
    });
    ['deploy', 'build'].forEach(function (id) { b += D.dots(id, 3, 2.6, 'key'); });
    ['edge', 'net', 'mon', 'm1'].forEach(function (id) { b += D.dots(id, 2, 4); });
    b += D.badge(cx, cy, { icon: 'server', r: 52, tone: 'key', title: 'Arc Forge platform', sub: 'forge server + one box per customer', ex: 'hero.core' });
    NODES.forEach(function (nd) {
      var p = P[nd.id], v = by[nd.id], c = costBy[nd.id], tag = '';
      if (heroMode !== 'off' && c) tag = money(heroMode === 'year' ? c.a * 12 : c.a, heroMode === 'year' ? ' a year' : ' a month') + (c.st === 'plan' ? ' (planned)' : '') + (c.guess || c.fx ? ' ~' : '');
      b += D.logo(p.x, p.y, { src: L[nd.id], r: p.r, tone: nd.off ? 'off' : '', title: nm(nd.id), sub: tag || (nd.off ? 'planned' : ''), ex: 'v.' + nd.id });
    });
    b += D.t(24, H - 16, heroMode === 'off' ? 'SOLID = LIVE · DASHED = APPROVED OR PLANNED · RED = THE DEPLOY PATH' : 'A MONTH FROM THE SUPPLIER REGISTER · ~ = ESTIMATE OR CONVERTED AT US$1 = A$' + FX, 'ex-tm');
    D.svg(el, W, H, b, 'Provider connection map', 900);
  }
  function heroInit() {
    var wrap = document.getElementById('fig-hero'); if (!wrap) return;
    wrap.innerHTML = '<div class="vl-money-bar"><span class="ex-tm">Costs</span><div class="ex-seg" role="group" aria-label="Costs on the map">' +
      [['off', 'Hidden'], ['month', 'A$ a month'], ['year', 'A$ a year']].map(function (o) { return '<button type="button" data-mode="' + o[0] + '" aria-pressed="' + (o[0] === heroMode) + '">' + o[1] + '</button>'; }).join('') +
      '</div><button type="button" class="ex-cellbtn" data-ex="hero.toggle">What the toggle shows</button></div><div id="fig-hero-svg" data-canvas></div>';
    var fig = document.getElementById('fig-hero-svg');
    heroDraw(fig);
    wrap.querySelectorAll('.ex-seg button').forEach(function (bt) {
      bt.addEventListener('click', function (e) { e.stopPropagation(); heroMode = bt.dataset.mode; wrap.querySelectorAll('.ex-seg button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === bt)); }); heroDraw(fig); });
    });
  }

  /* ---------- section: what each system costs now ---------- */
  function costInit() {
    var el = document.getElementById('fig-cost'); if (!el) return;
    var rows = liveCost.slice().sort(function (a, z) { return z.a - a.a; }).map(function (c) { return { label: nm(c.id) + (c.st === 'unverified' ? ' (historical)' : ''), value: Math.round(c.a), layer: c.id === 'linode' ? 'key' : '', ex: 'm.' + c.id }; });
    var kinds = ['platform', 'tools', 'business'].map(function (k) { return { label: KIND[k], value: Math.round(sum(liveCost.filter(function (c) { return c.k === k; }))), layer: k === 'platform' ? 'key' : '', ex: 'm.kind.' + k }; });
    var planned = planCost.map(function (c) { return { label: nm(c.id), value: Math.round(c.a), ex: 'm.' + c.id }; });
    ExCharts.views(el, { label: 'Costs', views: [
      { id: 'vendor', label: 'By vendor', draw: function (b) { ExCharts.bars(b, { label: 'A$ a month, live vendors', unit: '', rows: rows, labelW: 190 }); } },
      { id: 'kind', label: 'By kind', draw: function (b) { ExCharts.capacity(b, { label: 'Where the money goes', unit: '', limit: Math.round(sum(liveCost)), rows: [{ label: 'A$ ' + Math.round(sum(liveCost)) + ' a month', parts: kinds }] }); } },
      { id: 'next', label: 'Approved, not billed yet', draw: function (b) { ExCharts.bars(b, { label: 'A$ a month once live', unit: '', rows: planned, labelW: 190 }); } },
      { id: 'table', label: 'Table', draw: function (b) { ExCharts.table(b, { cols: ['Vendor', 'A$ a month', 'Kind', 'Status', 'Plan'], rows: COST.slice().sort(function (a, z) { return z.a - a.a; }).map(function (c) { return { cells: [nm(c.id), money(c.a) + (c.guess || c.fx ? ' ~' : ''), KIND[c.k], c.st === 'unverified' ? 'Unverified' : c.st === 'live' ? 'Billed now' : 'Approved, not billed', c.plan], ex: 'm.' + c.id }; }) }); } }
    ] });
  }

  /* ---------- section: cost as customers grow ----------
     Unit prices from vendor pages. Usage per customer is a guess and says so. Model tokens are left out on purpose. */
  var BOX = { '2gb': { n: 'Linode 2 GB', usd: 12 + 2.5 }, '4gb': { n: 'Linode 4 GB', usd: 24 + 5 }, '8gb': { n: 'Linode 8 GB', usd: 48 + 10 } };
  var SCALE = {
    tsIncluded: 50, tsPerDevice: 1, fixedDevices: 12,          // Tailscale Premium: 50 tagged devices, then US$1 each. fixedDevices is a guess.
    gfIncluded: 10000, gfPer1k: 6.5, seriesPerHost: 1000, fixedHosts: 8, // Grafana Cloud Pro. seriesPerHost and fixedHosts are guesses.
    cfIncluded: 50, cfPerUser: 7, usersPerCustomer: 2, fixedUsers: 3, // Cloudflare Access free plan to 50 users. usersPerCustomer is a guess.
    r2PerGb: 0.015, r2Included: 10, gbPerCustomer: 5                 // Cloudflare R2. gbPerCustomer is a guess.
  };
  var scale = { n: 20, box: '4gb', fixed: 'platform', view: 'chart' };
  function fixedCost(kind) { return sum(COST.filter(function (c) { return kind === 'all' || c.k === 'platform'; })); }
  function costAt(n, box, kind) {
    var boxes = usd(BOX[box].usd) * n;
    var devices = SCALE.fixedDevices + n, ts = usd(Math.max(0, devices - SCALE.tsIncluded) * SCALE.tsPerDevice);
    var series = (SCALE.fixedHosts + n) * SCALE.seriesPerHost, gf = usd(Math.max(0, series - SCALE.gfIncluded) / 1000 * SCALE.gfPer1k);
    var users = SCALE.fixedUsers + n * SCALE.usersPerCustomer, cf = users > SCALE.cfIncluded ? usd(users * SCALE.cfPerUser) : 0;
    var r2 = usd(Math.max(0, n * SCALE.gbPerCustomer - SCALE.r2Included) * SCALE.r2PerGb);
    var fixed = fixedCost(kind), total = fixed + boxes + ts + gf + cf + r2;
    return { fixed: fixed, boxes: boxes, ts: ts, gf: gf, cf: cf, r2: r2, total: total, per: n ? total / n : 0, varPer: n ? (total - fixed) / n : 0 };
  }
  var STEPS = [
    { at: SCALE.tsIncluded - SCALE.fixedDevices, t: 'Tailscale: past 50 devices', ex: 's.ts' },
    { at: Math.ceil((SCALE.gfIncluded - SCALE.fixedHosts * SCALE.seriesPerHost) / SCALE.seriesPerHost), t: 'Grafana: past 10,000 series', ex: 's.gf' },
    { at: Math.ceil((SCALE.cfIncluded - SCALE.fixedUsers) / SCALE.usersPerCustomer), t: 'Cloudflare Access: past 50 users', ex: 's.cf' }
  ];
  EX['s.model'] = { t: 'Scaling model', l: 'Estimate', d: 'The scaling model adds one set of per-customer costs to the fixed bills for each customer count.', x: [
    'Fixed: the platform bills from the cost section (' + money(fixedCost('platform'), ' a month') + '), or every bill we pay (' + money(fixedCost('all'), ' a month') + ').',
    'Per customer: one Linode box with backups, one tagged Tailscale device, one monitored host, two Access users and 5 GB of R2 backups.',
    'Unit prices come from the vendor pricing pages. The usage per customer is a guess and each step says so.',
    'Model calls are left out: today they are plans, not per-customer usage, and the target is that a customer pays its own provider or a metered ClawRouter.',
    'Exchange rate: US$1 = A$' + FX + ', an assumption.',
    'Linode charges the same list price in Sydney as elsewhere on its pricing page; a regional difference is not confirmed.',
    'Sources: ' + ['p.akamai-cpu', 'p.akamai-backups', 'p.tailscale', 'p.grafana', 'p.cfzt', 'p.r2'].map(src).join('; ') + '.'
  ] };
  EX['s.box'] = { t: 'Customer box', l: 'Per customer', d: 'A customer box is one Linode shared-CPU plan with the Backup Service.', x: ['2 GB: US$12 plus US$2.50 backup. 4 GB: US$24 plus US$5. 8 GB: US$48 plus US$10.', 'The customer build uses g6-standard-2, the 4 GB plan, with a firewall that drops all inbound traffic.', 'This is the largest per-customer line at every count.', 'Sources: ' + src('p.akamai-cpu') + '; ' + src('p.akamai-backups') + '.'] };
  EX['s.ts'] = { t: 'Tailscale devices', l: 'Step', d: 'Tailscale Premium includes 50 tagged devices, then charges US$1 a device a month.', x: ['Each customer box is one tagged device.', 'About 12 platform devices (guess) use the allowance first, so the step comes at about ' + STEPS[0].at + ' customers.', 'Source: ' + src('p.tailscale') + '.'] };
  EX['s.gf'] = { t: 'Grafana Cloud series', l: 'Step', d: 'Grafana Cloud Pro includes 10,000 active metric series, then charges from US$6.50 per 1,000.', x: ['A monitored host sends about 1,000 series (guess, node exporter plus containers).', 'About 8 platform hosts (guess) use the allowance first, so the step comes at about ' + STEPS[1].at + ' customers.', 'Logs: 50 GB a month included; not modelled.', 'Source: ' + src('p.grafana') + '.'] };
  EX['s.cf'] = { t: 'Cloudflare Access users', l: 'Step', d: 'Cloudflare Zero Trust is free to 50 users, then US$7 a user a month on pay-as-you-go.', x: ['Two users per customer is a guess.', 'Past 50, every user is billed, so the line jumps at about ' + STEPS[2].at + ' customers.', 'Customer sign-in moves to the self-hosted Keycloak, which may take Access off this path.', 'Source: ' + src('p.cfzt') + '.'] };
  EX['s.r2'] = { t: 'R2 backups', l: 'Per customer', d: 'Cloudflare R2 charges US$0.015 a gigabyte a month after 10 GB; egress is free.', x: ['5 GB a customer is a guess.', 'At 200 customers this is about ' + money(usd(200 * 5 * 0.015), ' a month') + ', the smallest line.', 'Source: ' + src('p.r2') + '.'] };
  EX['s.per'] = { t: 'Cost per customer', l: 'Result', d: 'Cost per customer is the total monthly cost divided by the customer count.', x: ['It falls fast at first, because the fixed bills are shared by more customers.', 'It flattens to the per-customer unit cost, about ' + money(costAt(200, '4gb', 'platform').varPer, ' a month') + ' with a 4 GB box.', 'Price the service above that line, plus the model calls the customer makes.'] };
  EX['s.total'] = { t: 'Total a month', l: 'Result', d: 'Total a month is the fixed bills plus every per-customer cost.', x: ['The slope is the per-customer unit cost.', 'Three steps mark where a free allowance ends.'] };

  function scaleDraw(el) {
    var W = 1100, H = 520, pl = 80, pr = 90, pt = 40, pb = 70, N = 200, b = '';
    var pts = [], maxT = 0;
    for (var i = 1; i <= N; i++) { var c = costAt(i, scale.box, scale.fixed); pts.push(c); if (c.total > maxT) maxT = c.total; }
    maxT = Math.ceil(maxT / 2000) * 2000;
    var maxP = Math.ceil(Math.min(costAt(1, scale.box, scale.fixed).per, 4000) / 500) * 500;
    var X = function (n) { return pl + (W - pl - pr) * (n - 1) / (N - 1); }, Y = function (v) { return pt + (H - pt - pb) * (1 - v / maxT); }, Y2 = function (v) { return pt + (H - pt - pb) * (1 - Math.min(v, maxP) / maxP); };
    for (var g = 0; g <= 4; g++) { var yy = pt + (H - pt - pb) * g / 4; b += '<path class="ex-lead" d="M' + pl + ' ' + yy + 'H' + (W - pr) + '"/>' + D.t(pl - 8, yy + 4, 'A$' + Math.round(maxT * (4 - g) / 4).toLocaleString('en-AU'), 'ex-tl', 'end') + D.t(W - pr + 8, yy + 4, 'A$' + Math.round(maxP * (4 - g) / 4).toLocaleString('en-AU'), 'ex-tl'); }
    [1, 25, 50, 100, 150, 200].forEach(function (n) { b += D.t(X(n), H - pb + 22, String(n), 'ex-tl', 'middle'); });
    b += D.t((pl + W - pr) / 2, H - 14, 'CUSTOMERS →', 'ex-tm', 'middle') + D.t(pl, 22, 'TOTAL A$ A MONTH', 'ex-tm') + D.t(W - pr, 22, 'A$ PER CUSTOMER', 'ex-ta', 'end');
    STEPS.forEach(function (s) { if (s.at < 1 || s.at > N) return; b += D.hit(s.ex, '<path class="ex-line ex-line--off" d="M' + X(s.at).toFixed(1) + ' ' + pt + 'V' + (H - pb) + '"/>' + '<text class="ex-tl" x="' + (X(s.at) + 4).toFixed(1) + '" y="' + (pt + 14) + '" transform="rotate(90 ' + (X(s.at) + 4).toFixed(1) + ' ' + (pt + 14) + ')">' + esc(s.t) + '</text>'); });
    var dT = pts.map(function (c, i) { return (i ? 'L' : 'M') + X(i + 1).toFixed(1) + ' ' + Y(c.total).toFixed(1); }).join('');
    var dP = pts.map(function (c, i) { return (i ? 'L' : 'M') + X(i + 1).toFixed(1) + ' ' + Y2(c.per).toFixed(1); }).join('');
    b += D.hit('s.total', '<path class="ex-line" style="stroke-width:2.5" d="' + dT + '"/>');
    b += D.hit('s.per', '<path class="ex-line ex-line--key" style="stroke-width:2.5" d="' + dP + '"/>');
    var n = scale.n, c = costAt(n, scale.box, scale.fixed);
    b += '<path class="ex-lead" d="M' + X(n).toFixed(1) + ' ' + pt + 'V' + (H - pb) + '"/>';
    b += '<circle class="ex-solid" cx="' + X(n).toFixed(1) + '" cy="' + Y(c.total).toFixed(1) + '" r="6"/><circle class="ex-solid ex-solid--key" cx="' + X(n).toFixed(1) + '" cy="' + Y2(c.per).toFixed(1) + '" r="6"/>';
    var lx = n > 120 ? X(n) - 250 : X(n) + 14, ly = Math.min(Y(c.total), Y2(c.per)) - 70;
    if (ly < pt + 10) ly = pt + 10;
    b += '<rect class="ex-box" x="' + lx.toFixed(1) + '" y="' + ly.toFixed(1) + '" width="236" height="62" rx="8"/>' +
      D.t(lx + 10, ly + 20, n + ' customers: ' + money(c.total, ' a month'), 'ex-t') + D.t(lx + 10, ly + 38, money(c.per, ' per customer'), 'ex-ta') + D.t(lx + 10, ly + 54, 'boxes ' + money(c.boxes) + ' · tailnet ' + money(c.ts) + ' · grafana ' + money(c.gf) + ' · access ' + money(c.cf), 'ex-tl');
    b += D.stamp(W - 330, H - 20, 'ESTIMATE · GUESSES MARKED');
    D.svg(el, W, H, b, 'Cost as customers grow', 820);
  }
  function scaleTable(el) {
    ExCharts.table(el, { cols: ['Customers', 'Fixed', 'Boxes', 'Tailnet', 'Grafana', 'Access', 'R2', 'Total a month', 'Per customer'], rows: [1, 5, 10, 25, 50, 100, 150, 200].map(function (n) {
      var c = costAt(n, scale.box, scale.fixed);
      return { cells: [String(n), money(c.fixed), money(c.boxes), money(c.ts), money(c.gf), money(c.cf), money(c.r2), money(c.total), money(c.per)], ex: n === scale.n ? 's.per' : 's.model' };
    }) });
  }
  function scaleInit() {
    var wrap = document.getElementById('fig-scale'); if (!wrap) return;
    function seg(name, opts, cur, label) { return '<span class="ex-tm">' + label + '</span><div class="ex-seg" role="group" aria-label="' + label + '" data-seg="' + name + '">' + opts.map(function (o) { return '<button type="button" data-v="' + o[0] + '" aria-pressed="' + (o[0] === cur) + '">' + o[1] + '</button>'; }).join('') + '</div>'; }
    wrap.innerHTML = '<div class="vl-money-bar vl-scale-bar">' +
      '<label class="vl-range"><span class="ex-tm">Customers <b id="vl-scale-n">' + scale.n + '</b></span><input type="range" min="1" max="200" value="' + scale.n + '" aria-label="Customers"></label>' +
      seg('box', [['2gb', '2 GB box'], ['4gb', '4 GB box'], ['8gb', '8 GB box']], scale.box, 'Customer box') +
      seg('fixed', [['platform', 'Platform bills'], ['all', 'Every bill we pay']], scale.fixed, 'Fixed cost') +
      seg('view', [['chart', 'Chart'], ['table', 'Table']], scale.view, 'View') +
      '<button type="button" class="ex-cellbtn" data-ex="s.model">How the model works</button></div><div id="fig-scale-body"></div>';
    var body = document.getElementById('fig-scale-body');
    function draw() { body.className = scale.view === 'chart' ? 'ex-figure' : ''; body.style.overflowX = ''; if (scale.view === 'chart') scaleDraw(body); else scaleTable(body); document.dispatchEvent(new CustomEvent('ex:drawn')); }
    draw();
    wrap.querySelector('input[type=range]').addEventListener('input', function (e) { scale.n = +e.target.value; document.getElementById('vl-scale-n').textContent = scale.n; draw(); });
    wrap.querySelectorAll('.ex-seg').forEach(function (sg) {
      sg.querySelectorAll('button').forEach(function (bt) {
        bt.addEventListener('click', function (e) { e.stopPropagation(); scale[sg.dataset.seg] = bt.dataset.v; sg.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === bt)); }); draw(); });
      });
    });
  }

  heroInit(); costInit(); scaleInit();
  window.VL_MONEY = { COST: COST, FX: FX, costAt: costAt, BOX: BOX, SCALE: SCALE };
})();
