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
  html = html.replace(/<script src="([^"]+)"><\/script>/g, (match, href) => (
    local(href)
      ? `<script data-ex-kit="${path.basename(href)}">\n${load(href).replace(/<\/script/gi, '<\\/script')}</script>`
      : match
  ));
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, html);
}

assertKeyholderMatchesSpec();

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
