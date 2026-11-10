// Offline source fixture; invokes only the supplied native plugin's registration.
// No Gateway, config writer, reload, model call or deployment is started.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

assert.ok(process.argv[2] && path.isAbsolute(process.argv[2]),
  'Supply the absolute native dist/extensions/agent-guidance/index.js path.');
const { default: plugin } = await import(pathToFileURL(process.argv[2]).href);
const start = performance.now();
const source = fs.readFileSync(new URL('../../../docs/operations/agent-safeguards.md', import.meta.url));
const text = new TextDecoder('utf-8', { fatal: true }).decode(source);
assert.ok(text.trim() && !text.includes('\0') && source.length <= 16384);
const patch = JSON.parse(fs.readFileSync(new URL('./config.patch.json', import.meta.url), 'utf8'));
assert.deepEqual(Object.keys(patch), ['plugins']);
assert.deepEqual(Object.keys(patch.plugins), ['entries']);
assert.deepEqual(Object.keys(patch.plugins.entries), ['agent-guidance']);
const entry = patch.plugins.entries['agent-guidance'];
assert.equal(entry.enabled, false);
assert.deepEqual(entry.hooks, { allowConversationAccess: false, allowPromptModification: false });
assert.deepEqual(entry.config, {
  directory: '/etc/arcforge/agent-guidance/arc',
  agents: ['arc'],
  append: ['instructions.md'],
});
assert.equal(plugin.configSchema.safeParse(entry.config).success, true);
const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'platform-guidance-fixture-'));
try {
  fs.writeFileSync(path.join(directory, 'instructions.md'), source);
  let hook;
  plugin.register({
    pluginConfig: { ...entry.config, directory },
    on(name, callback) {
      assert.equal(name, 'before_prompt_build');
      hook = callback;
    },
  });
  assert.deepEqual(hook({}, { agentId: 'arc' }), { appendSystemContext: text });
  for (const agentId of ['Arc', 'aegis', 'roboforge', undefined]) {
    assert.equal(hook({}, { agentId }), undefined);
  }
} finally {
  fs.rmSync(directory, { recursive: true, force: true });
}
for (const relative of ['./README.md', '../../../docs/operations/README.md']) {
  const file = new URL(relative, import.meta.url);
  for (const [, link] of fs.readFileSync(file, 'utf8').matchAll(/\[[^\]]*\]\(([^)]+)\)/g)) {
    if (/^(https?:|#)/.test(link)) continue;
    assert.ok(fs.existsSync(new URL(link.split('#')[0], file)), 'Broken relative link: ' + link);
  }
}
console.log('PASS: dormant scope, native plugin config schema, exact Arc-only contribution, UTF-8/size and relative links.');
console.log('Policy bytes=' + source.length + ' sha256=' + createHash('sha256').update(source).digest('hex'));
console.log('Fixture elapsed=' + (performance.now() - start).toFixed(1) + ' ms');
console.log('Offline only: no outer-hook authorization, main runtime, protected-file permissions or live acceptance certified.');
