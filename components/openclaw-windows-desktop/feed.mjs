import { createHash, createPublicKey, verify } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import assert from "node:assert/strict";

const dir = process.argv[2];
const read = name => readFileSync(join(dir, name));
const pin = JSON.parse(readFileSync(new URL("./release.json", import.meta.url)));
const receipt = JSON.parse(read("build.json"));
assert.equal(receipt.version, pin.version);
assert.equal(receipt.upstreamCommit, pin.upstreamCommit);
assert.match(pin.version, /^\d{4}\.\d+\.\d+-arcforge\.[1-9]\d*$/);
const filename = 'arc-forge-openclaw-windows_' + pin.version + '_x64-setup.exe';
const bytes = read(filename);
assert.equal(createHash("sha256").update(bytes).digest("hex"), receipt.installerSha256.toLowerCase());
const signature = read(filename + ".sig").toString().trim();
function packet(encoded) {
  const lines = Buffer.from(encoded, "base64").toString().split(/\r?\n/);
  return Buffer.from(lines[1], "base64");
}
const key = packet(readFileSync(new URL("./windows.pub", import.meta.url), "utf8"));
const sig = packet(signature);
assert.equal(key.length, 42);
assert.equal(sig.length, 74);
assert.deepEqual(key.subarray(2, 10), sig.subarray(2, 10));
assert.equal(sig.subarray(0, 2).toString(), "ED");
const publicKey = createPublicKey({
  key: Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), key.subarray(10)]),
  type: "spki", format: "der"
});
assert(verify(null, createHash("blake2b512").update(bytes).digest(), publicKey, sig.subarray(10)));
const url = "https://github.com/arcforgelabs/openclaw/releases/download/desktop-v" + pin.version + "/" + filename;
const feed = { version: pin.version, platforms: { "windows-x86_64": { url, signature } } };
writeFileSync(join(dir, "latest-windows.json"), JSON.stringify(feed, null, 2) + "\n", { flag: "wx" });
