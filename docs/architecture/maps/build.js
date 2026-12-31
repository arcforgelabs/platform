#!/usr/bin/env node
// Rebuild both architecture maps into self-contained HTML files.
// Local style and script links are inlined and marked data-ex-kit, the same
// way the explainer kit's scripts/bundle does it. Remote links (the font
// stylesheet) stay as links.
//
// Usage, from anywhere:
//   node docs/architecture/maps/build.js           write both HTML files
//   node docs/architecture/maps/build.js --check   fail if a committed file would change
'use strict';
const fs = require('fs');
const path = require('path');
const os = require('os');

const root = __dirname;
const check = process.argv.includes('--check');
if (process.argv.length > 3 || (process.argv.length === 3 && !check)) {
  console.error('usage: node build.js [--check]');
  process.exit(2);
}

function read(file) {
  return fs.readFileSync(file, 'utf8');
}

function assertKeyholderMatchesSpec() {
  const specPath = path.join(root, 'specs/key-holder-view.json');
  const jsPath = path.join(root, 'vendor-landscape/src/keyholder.js');
  const spec = JSON.parse(read(specPath));
  const body = read(jsPath)
    .replace(/^\/\*[\s\S]*?\*\/\s*/, '')
    .replace(/^window\.VL_KH\s*=\s*/, '')
    .replace(/;\s*$/, '');
  let embedded;
  try {
    embedded = JSON.parse(body);
  } catch (error) {
    console.error('vendor-landscape/src/keyholder.js is not a JSON assignment: ' + error.message);
    process.exit(1);
  }
  if (JSON.stringify(spec) !== JSON.stringify(embedded)) {
    console.error('vendor-landscape/src/keyholder.js does not match specs/key-holder-view.json.');
    console.error('Edit the spec, copy the object into keyholder.js as window.VL_KH, then rebuild.');
    process.exit(1);
  }
}

function bundle(src, out) {
  const dir = path.dirname(path.resolve(src));
  const local = (href) => !/^(https?:)?\/\//.test(href);
  const load = (href) => fs.readFileSync(path.resolve(dir, href), 'utf8');
  let html = fs.readFileSync(src, 'utf8');
  html = html.replace(/<link rel="stylesheet" href="([^"]+)">/g, (match, href) => (
    local(href) ? `<style data-ex-kit="${path.basename(href)}">\n${load(href)}</style>` : match
  ));
  // Local script includes occupy a whole line in the source templates.
  // Reject unsupported include syntax instead of silently shipping a broken map.
  const prefix = '<script src="';
  const suffix = '"></script>';
  html = html.split('\n').map((line) => {
    const tag = line.trim();
    const lower = tag.toLowerCase();
    if (!lower.startsWith('<script') || !/\bsrc\s*=/.test(lower)) return line;
    if (!lower.startsWith(prefix) || !lower.endsWith(suffix)) {
      throw new Error('Expected a single script include in ' + src);
    }
    const href = tag.slice(prefix.length, -suffix.length);
    if (!local(href)) return line;
    if (!/^[a-zA-Z0-9_./-]+\.js$/.test(href) || !path.resolve(dir, href).startsWith(root + path.sep)) {
      throw new Error('Invalid script path in ' + src);
    }
    const script = load(href).replace(/<\/script/gi, '<\\/script');
    return `<script data-ex-kit="${path.basename(href)}">\n${script}</script>`;
  }).join('\n');
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, html);
}

function assertProviderView() {
  const vm = require('vm');
  const sandbox = { window: {} };
  vm.runInNewContext(read(path.join(root, 'shared/vendors.js')), sandbox, { filename: 'vendors.js' });
  const { VL_V: vendors, VL_field: field, VL_plain: plain, VL_providerGroup: group } = sandbox.window;
  if (typeof field !== 'function' || typeof plain !== 'function' || typeof group !== 'function') {
    console.error('shared/vendors.js is missing VL_field, VL_plain or VL_providerGroup.');
    process.exit(1);
  }
  const lines = (list) => [
    list.map((v) => field(v.j)).join('; '),
    list.map((v) => field(v.oss)).join('; '),
    list.map((v) => field(v.n) + ', ' + plain(v.cost)).join('; '),
    list.map((v) => field(v.n) + ', ' + plain(v.acct)).join('; '),
    list.map((v) => field(v.n) + ', ' + plain(v.exit)).join('; '),
  ];
  const blank = lines([{}]);
  if (!blank.every((sentence) => sentence.includes('Not recorded'))) {
    console.error('A vendor with no optional fields must render as Not recorded. Got: ' + blank.join(' | '));
    process.exit(1);
  }
  const byGroup = {};
  for (const vendor of vendors) {
    lines([vendor]);
    const name = group(vendor.co);
    (byGroup[name] = byGroup[name] || []).push(vendor);
  }
  for (const name of Object.keys(byGroup)) lines(byGroup[name]);
  for (const banned of ['Linux Foundation project', 'Open-source foundation project']) {
    if (byGroup[banned]) {
      console.error('Providers view still has its own group for ' + banned + '.');
      process.exit(1);
    }
  }
  const community = (byGroup['Open-source project'] || []).map((vendor) => vendor.id);
  for (const id of ['linux', 'openbao', 'opentofu', 'dtrack']) {
    if (!community.includes(id)) {
      console.error(id + ' is not in the open-source community group.');
      process.exit(1);
    }
  }
  const expect = {
    alloy: ['Apache 2.0', 'Grafana Labs', 'same collector'],
    loki: ['AGPL', 'Grafana Labs', 'same log store'],
    syft: ['Apache 2.0', 'Anchore', 'same scanner'],
    dtrack: ['Apache 2.0', 'OWASP', 'same service'],
  };
  for (const [id, bits] of Object.entries(expect)) {
    const text = plain(vendors.find((vendor) => vendor.id === id).exit);
    for (const bit of bits) {
      if (!text.includes(bit)) {
        console.error(id + ' way out is missing "' + bit + '": ' + text);
        process.exit(1);
      }
    }
  }
  const page = read(path.join(root, 'vendor-landscape/src/vendor-landscape.src.html'));
  if (/v\.(exit|cost|acct|how|fail|co|n)\.replace/.test(page)) {
    console.error('vendor-landscape.src.html still calls replace on an optional vendor field.');
    process.exit(1);
  }
  if (!page.includes('VL_providerGroup') || !page.includes('VL_plain') || !page.includes('VL_field')) {
    console.error('vendor-landscape.src.html does not use the shared field guards.');
    process.exit(1);
  }
  const wireguard = vendors.find((vendor) => vendor.id === 'wireguard');
  if (!wireguard || wireguard.only !== 'current' || !String(wireguard.note).includes('claim under test')) {
    console.error('WireGuard must stay current-only, and a monitoring-box claim must be marked under test.');
    process.exit(1);
  }
  if (/tg:\s*\[\s*\[[^\]]*wireguard/.test(page) || page.includes('slot:wg') || page.includes('Remove WireGuard?')) {
    console.error('Target still places WireGuard or asks whether to remove it.');
    process.exit(1);
  }
  if (!page.includes('Removed in Target')) {
    console.error('The target note for WireGuard is missing.');
    process.exit(1);
  }
  console.log('Providers view: ' + vendors.length + ' vendors, ' + Object.keys(byGroup).length + ' groups, no throw.');
}

assertKeyholderMatchesSpec();
assertProviderView();

const pages = [
  ['vendor-landscape/src/vendor-landscape.src.html', 'vendor-landscape/vendor-landscape.html'],
  ['system-map/src/system-map.src.html', 'system-map/system-map.html'],
];

let failed = false;
for (const [srcRel, outRel] of pages) {
  const src = path.join(root, srcRel);
  const committed = path.join(root, outRel);
  if (check) {
    const tmp = path.join(os.tmpdir(), `architecture-maps-${process.pid}-${path.basename(outRel)}`);
    bundle(src, tmp);
    const built = fs.readFileSync(tmp);
    fs.unlinkSync(tmp);
    if (!fs.existsSync(committed)) {
      console.error(outRel + ' is missing. Run node build.js and commit it.');
      failed = true;
      continue;
    }
    const current = fs.readFileSync(committed);
    if (!current.equals(built)) {
      console.error(`${outRel} does not match a fresh build (${current.length} bytes committed, ${built.length} bytes built).`);
      failed = true;
    } else {
      console.log(`${outRel} matches (${current.length} bytes).`);
    }
  } else {
    bundle(src, committed);
    console.log('wrote ' + outRel + ' (' + fs.statSync(committed).size + ' bytes)');
  }
}

if (failed) process.exit(1);
