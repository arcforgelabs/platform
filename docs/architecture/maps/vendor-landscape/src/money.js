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
  var FX = 1.53; // A$ per US$1, 21 December 2026, rounded. Marked as a guess everywhere it is used.
  function usd(x) { return x * FX; }

  // One forecast per payer. Included services stay in the inventory.
  var COST = V.filter(function (v) { return v.forecast; }).map(function (v) {
    var f = v.forecast;
    return { id: v.id, a: f.jan, k: f.kind, st: 'live', plan: f.plan, day: f.day, feb: f.feb, mar: f.mar };
  });
  var KIND = { platform: 'Infrastructure', tools: 'Tools', business: 'Business' };
  function sum(list, month) {
    return list.reduce(function (s, c) { return s + Math.round(c[month || 'a'] * 100); }, 0) / 100;
  }
  function cash(value) { return 'A$' + value.toLocaleString('en-AU', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function nm(id) { return window.VL_field(by[id].n).replace(/\s*\(.*\)$/, ''); }
  var costBy = {};
  COST.forEach(function (c) {
    costBy[c.id] = c;
    EX['m.' + c.id] = { t: nm(c.id), l: KIND[c.k] + ' · forecast', d: c.plan, x: [
      'January ' + cash(c.a) + ' · February ' + cash(c.feb) + ' · March ' + cash(c.mar),
      'Billing day · ' + c.day, src('sup')
    ] };
  });
  Object.keys(KIND).forEach(function (k) {
    var rows = COST.filter(function (c) { return c.k === k; });
    EX['m.kind.' + k] = { t: KIND[k], l: 'January 2027', d: cash(sum(rows)), x: rows.map(function (c) { return nm(c.id) + ' · ' + cash(c.a); }) };
  });
  EX['m.total'] = { t: 'Q1 supplier payments', l: 'Sure · 21 December 2026', d: 'January ' + cash(sum(COST)) + ' · February ' + cash(sum(COST, 'feb')) + ' · March ' + cash(sum(COST, 'mar')), x: [
    'February also has a provisional A$3 BAS payment outside supplier costs.',
    'Confirm the annual insurance quote and the Vultr payment allocation. Allow another A$373.52 if the credit did not apply.',
    'Starlink Mini is paid outside the business budget. Stripe fees vary with sales.',
    'Claude, Replit, Azure, Gemini and ClickUp have no Q1 subscriptions budgeted. Anthropic A$7.76 and OpenRouter A$9.04 on 19 December were one-off API tests.',
    src('sup')
  ] };
  EX['m.fx'] = { t: 'Planning rate', l: 'Estimate', d: 'US$1 = A$' + FX, x: [src('sup')] };

  /* ---------- the hero: providers as a circuit board, with every provider-to-provider link ----------
     Each node: a vendor id (logo from VL_LOGOS) with an angle and ring. ring 1 = core, ring 2 = around it. off = planned (dashed). */
  var NODES = [
    { id: 'linode', ring: 1, a: 180 }, { id: 'cloudflare', ring: 1, a: 300 }, { id: 'tailscale', ring: 1, a: 225 },
    { id: 'github', ring: 1, a: 0 }, { id: 'workspace', ring: 1, a: 90 }, { id: 'bitwarden', ring: 1, a: 135 },
    { id: 'grafanacloud', ring: 1, a: 45 }, { id: 'vultr', ring: 1, a: 270 },
    { id: 'ventraip', ring: 2, a: 318 }, { id: 'googlecloud', ring: 2, a: 292 }, { id: 'yubico', ring: 2, a: 112 },
    { id: 'keycloak', ring: 2, a: 250 }, { id: 'openbao', ring: 2, a: 205 }, { id: 'wazuh', ring: 2, a: 270 },
    { id: 'blacksmith', ring: 2, a: 340 }, { id: 'xai', ring: 2, a: 357 }, { id: 'openai', ring: 2, a: 14 }, { id: 'redbark', ring: 2, a: 31 },
    { id: 'sentry', ring: 2, a: 60 }, { id: 'telegram', ring: 2, a: 88 }, { id: 'twilio', ring: 2, a: 124 }, { id: 'chatwoot', ring: 2, a: 143, off: true },
    { id: 'stripe', ring: 2, a: 161 }, { id: 'xero', ring: 2, a: 228 }
  ];
  /* Links between providers. from, to: node ids or 'core'. l: what moves. key: the one red path. off: planned. ex: pop-up. */
  var LINKS = [
    { from: 'github', to: 'core', l: 'reviewed source', key: true, id: 'deploy', ex: 'hl.deploy' },
    { from: 'core', to: 'linode', l: 'OpenTofu builds boxes', key: true, id: 'build', ex: 'hl.build' },
    { from: 'linode', to: 'core', l: 'hosts the forge server', ex: 'hl.hosts' },
    { from: 'github', to: 'blacksmith', l: 'CI runners', ex: 'hl.push' },
    { from: 'ventraip', to: 'cloudflare', l: 'name servers', ex: 'hl.ns' },
    { from: 'cloudflare', to: 'core', l: 'tunnels, Access, R2', id: 'edge', ex: 'hl.edge' },
    { from: 'redbark', to: 'vultr', l: 'Sure feeds', ex: 'hl.site' },
    { from: 'tailscale', to: 'core', l: 'private network', id: 'net', ex: 'hl.net' },
    { from: 'workspace', to: 'tailscale', l: 'sign-in', ex: 'hl.sso' },
    { from: 'workspace', to: 'grafanacloud', l: 'sign-in', ex: 'hl.sso' },
    { from: 'workspace', to: 'linode', l: 'sign-in today', ex: 'hl.sso' },
    { from: 'yubico', to: 'workspace', l: 'passkey', ex: 'hl.key' },
    { from: 'yubico', to: 'bitwarden', l: 'hardware key', ex: 'hl.key' },
    { from: 'core', to: 'grafanacloud', l: 'metrics', id: 'mon', ex: 'hl.mon' },
    { from: 'core', to: 'sentry', l: 'error reports', ex: 'hl.sentry' },
    { from: 'vultr', to: 'wazuh', l: 'hosts', ex: 'hl.wazuh' },
    { from: 'wazuh', to: 'grafanacloud', l: 'alerts unverified', off: true, ex: 'hl.wazuh' },
    { from: 'googlecloud', to: 'keycloak', l: 'staff box', ex: 'hl.kc' },
    { from: 'linode', to: 'keycloak', l: 'customer box', ex: 'hl.kc' },
    { from: 'keycloak', to: 'openbao', l: 'staff sign-in', ex: 'hl.bao' },
    { from: 'openbao', to: 'core', l: 'machine secrets', ex: 'hl.bao' },
    { from: 'core', to: 'xai', l: 'Grok access', ex: 'hl.models' },
    { from: 'core', to: 'openai', id: 'm1', l: 'AI tools', ex: 'hl.models' },
    { from: 'telegram', to: 'core', l: 'chat channel', ex: 'hl.chat' },
    { from: 'stripe', to: 'core', l: 'customer billing', ex: 'hl.stripe' },
    { from: 'stripe', to: 'xero', l: 'payouts to the books', ex: 'hl.xero' }
  ];
  var HL = {
    'hl.deploy': ['Reviewed source reaches the gateway', 'Supplier link', 'Reviewed source reaches the gateway. Tailscale policy applies on merge. Other rollouts follow their own approval gates.', [src('sup')]],
    'hl.build': ['OpenTofu builds the boxes', 'Link · live', 'OpenTofu on the forge server creates and changes every Linode and Vultr box from code.', ['State is encrypted and kept in Cloudflare R2.', 'Hand-built boxes are a red flag and are being deleted (platform issue 199).', 'Each box gets one job, one tailnet tag and its secrets at deploy time.', 'Source: ' + src('pr100') + '.']],
    'hl.hosts': ['Linode hosts the forge server', 'Link · live', 'The forge server, prod-forge-gateway, is a Linode in Sydney.', ['It holds the provider write keys, so it is Tier 1 on the security map.', 'A fresh forge server is built from code before customer data moves (platform issue 150).', 'Source: ' + src('vps') + '.']],
    'hl.push': ['GitHub workflows use Blacksmith runners', 'Supplier link', 'GitHub workflows use Blacksmith runners.', [src('sup')]],
    'hl.ns': ['Name servers', 'Link · live', 'VentraIP registers arcforge.au and points its name servers at Cloudflare.', ['The registrar can move the domain, which is Google’s recovery path, so it is Tier 0 on the security map.', 'VentraIP has no hardware key option; it keeps a code app.', 'Source: ' + src('sup') + '.']],
    'hl.edge': ['Tunnels, Access and R2', 'Link · live', 'Cloudflare fronts every gateway with a tunnel and an Access sign-in gate, and holds backups and state in R2.', ['No customer box has a public port: traffic enters through the tunnel.', 'The forecast covers Workers, R2 and PlanetScale in one bill.', 'The docs site (docs.arcforge.au) is R2 plus a Worker, on the free tier.', 'Source: ' + src('sup') + '.']],
    'hl.site': ['Redbark supplies bank feeds to Sure on Vultr', 'Supplier link', 'Redbark supplies bank feeds to Sure on Vultr.', [src('sup')]],
    'hl.net': ['Private network', 'Link · live', 'Tailscale joins every box and workstation into one private network, the tailnet.', ['Each box carries one tag; grants say which tag reaches which port.', 'Premium plan: 50 tagged devices are included, then US$1 a device a month.', 'Tailscale SSH is off on every host; OpenSSH over the tailnet is the one door.', 'Source: ' + src('net') + '; ' + src('p.tailscale') + '.']],
    'hl.sso': ['Sign-in through Google', 'Link · live', 'Google Workspace samuel@ signs in to Tailscale, Grafana Cloud and the Linode console with a security key only.', ['Planned: Linode moves to the staff Keycloak by SAML (platform issue 182).', 'identity@ is the Tier 0 Super admin and stays off these tools.', 'Source: ' + src('ws') + '.']],
    'hl.key': ['Hardware keys', 'Link · live', 'Three YubiKeys are the second factor on Google, Bitwarden, GitHub and Cloudflare.', ['Only the Google and Bitwarden links are drawn; the GitHub and Cloudflare owner sign-ins use the same keys.', 'No backup codes, code apps or paper codes may skip the keys (Samuel, 26 October 2026).', 'One key goes offsite.', 'Source: ' + src('plt') + '.']],
    'hl.mon': ['Alloy sends telemetry to Grafana Cloud', 'Supplier link', 'Alloy sends metrics to Grafana Cloud. Verify log delivery separately.', [src('sup')]],
    'hl.sentry': ['Error reports', 'Link · live', 'Applications send crash and error reports to Sentry.', ['Free plan.', 'Source: ' + src('sup') + '.']],
    'hl.wazuh': ['Vultr hosts Wazuh and its backups', 'Supplier link', 'Vultr hosts Wazuh and its backups. Delivery to Grafana is unverified.', [src('sup')]],
    'hl.kc': ['Google Cloud hosts staff Keycloak', 'Supplier link', 'Google Cloud hosts staff Keycloak. Linode hosts customer Keycloak.', [src('sup')]],
    'hl.bao': ['OpenBao runs on Linode and provides machine secrets', 'Supplier link', 'OpenBao runs on Linode and provides machine secrets.', [src('sup')]],
    'hl.models': ['OpenAI tools are covered by the Pro plan', 'Supplier link', 'Staff use ChatGPT Pro and X for Grok access. No recurring xAI API spend assumed.', [src('sup')]],
    'hl.chat': ['Chat channel', 'Link · live', 'Telegram is a chat channel into OpenClaw agents.', ['Free.', 'Source: ' + src('tg') + '.']],
    'hl.stripe': ['Transaction fees depend on sales', 'Supplier link', 'Transaction fees depend on sales.', [src('sup')]],
    'hl.xero': ['Payouts to the books', 'Link · live', 'Stripe payouts land in Xero, the accounting system.', ['Source: ' + src('sup') + '.']]
  };
  Object.keys(HL).forEach(function (k) { var h = HL[k]; EX[k] = { t: h[0], l: h[1], d: h[2], x: h[3] }; });
  EX['hero.core'] = { t: 'Arc Forge platform', l: 'The centre', d: 'The platform is the forge server plus one gateway box per customer, all built from code.', x: [
    'The forge server (prod-forge-gateway) runs the deploys and holds the provider write keys.',
    'Each customer gets one Linode box, one tailnet tag, one Cloudflare tunnel and one Access gate.',
    'Every arrow on this map is a real link between two providers, or between a provider and the platform.',
    'The red path is the deploy path: reviewed source feeds the gateway.',
    'Dashed plates and arrows are approved or planned, not built.',
    'Toggle the costs to see what each provider is paid in January, February or March.',
    'Source: ' + src('plt') + '.'
  ] };
  EX['hero.toggle'] = { t: 'Q1 2027', l: 'Forecast', d: 'Select a month for estimated payments. The cost table lists all suppliers, including those outside this diagram.', x: [src('sup')] };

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
      if (heroMode !== 'off' && c) tag = cash(c[heroMode]);
      b += D.logo(p.x, p.y, { src: L[nd.id], r: p.r, tone: nd.off ? 'off' : '', title: nm(nd.id), sub: tag || (nd.off ? 'planned' : ''), ex: 'v.' + nd.id });
    });
    b += D.t(24, H - 16, heroMode === 'off' ? 'SOLID = LIVE · DASHED = PLANNED OR UNVERIFIED · RED = THE DEPLOY PATH' : 'Q1 2027 ESTIMATE · US$1 = A$' + FX, 'ex-tm');
    D.svg(el, W, H, b, 'Provider connection map', 900);
  }
  function heroInit() {
    var wrap = document.getElementById('fig-hero'); if (!wrap) return;
    wrap.innerHTML = '<div class="vl-money-bar"><span class="ex-tm">Costs</span><div class="ex-seg" role="group" aria-label="Costs on the map">' +
      [['off', 'Hidden'], ['a', 'Jan'], ['feb', 'Feb'], ['mar', 'Mar']].map(function (o) { return '<button type="button" data-mode="' + o[0] + '" aria-pressed="' + (o[0] === heroMode) + '">' + o[1] + '</button>'; }).join('') +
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
    var ordered = COST.slice().sort(function (a, b) { return b.a - a.a; });
    var rows = ordered.map(function (c) { return { label: nm(c.id), value: c.a, layer: c.id === 'openai' ? 'key' : '', ex: 'm.' + c.id }; });
    var kinds = ['platform', 'tools', 'business'].map(function (k) { return { label: KIND[k], value: sum(COST.filter(function (c) { return c.k === k; })), layer: k === 'platform' ? 'key' : '', ex: 'm.kind.' + k }; });
    ExCharts.views(el, { label: 'Costs', views: [
      { id: 'vendor', label: 'By vendor', draw: function (b) { ExCharts.bars(b, { label: 'January 2027 · AUD', unit: '', rows: rows, labelW: 190 }); } },
      { id: 'kind', label: 'By kind', draw: function (b) { ExCharts.capacity(b, { label: 'Where the money goes', unit: '', limit: sum(COST), rows: [{ label: 'A$ ' + sum(COST) + ' in January', parts: kinds }] }); } },
      { id: 'table', label: 'Q1 payments', draw: function (b) {
        ExCharts.table(b, { cols: ['Supplier', 'Day', 'Jan', 'Feb', 'Mar', 'Basis'], rows: ordered.map(function (c) {
          return { cells: [nm(c.id), c.day, cash(c.a), cash(c.feb), cash(c.mar), c.plan], ex: 'm.' + c.id };
        }).concat([{ cells: ['Suppliers', '', cash(sum(COST)), cash(sum(COST, 'feb')), cash(sum(COST, 'mar')), 'Excludes BAS'], ex: 'm.total' }]) });
      } }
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
  function fixedCost(kind) { return sum(COST.filter(function (c) { return kind === 'all' || c.k === 'platform' || c.id === 'workspace'; }), 'mar'); }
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
    'March recurring forecast excluding the annual insurance payment, platform including Workspace sign-in (' + money(fixedCost('platform'), ' a month') + '), or all March suppliers (' + money(fixedCost('all'), ' a month') + ').',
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
