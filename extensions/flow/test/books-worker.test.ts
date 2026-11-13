import { execFileSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { beforeAll, expect, it } from "vitest";
import { sha, useTempDirs } from "./support.js";

// The worker runs from the built output, as it does in the Gateway.
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
type ClientModule = typeof import("../src/storage/client.js");
let client: ClientModule;
beforeAll(async () => {
  execFileSync(process.execPath, [path.join(root, "node_modules/typescript/bin/tsc"), "-p", root], { stdio: "inherit" });
  client = (await import(path.join(root, "dist/storage/client.js"))) as ClientModule;
}, 60_000);

const temp = useTempDirs();

it("the books worker writes and reads off the main thread and reports errors by class", async () => {
  const books = await client.BooksClient.start(path.join(temp.make(), "books.sqlite"));
  const receipt = await books.writeBatch({
    requestId: "sync-00000100", actor: "sync",
    items: [{ kind: "invoice", state: "awaiting", source: { provider: "xero", key: "w1", sha256: sha("w") } }],
  });
  const id = receipt.outcomes[0]!.id;
  expect(await books.sourceCheck({ provider: "xero", key: "w1", sha256: sha("w") })).toEqual({ state: "unchanged", workItemId: id });
  expect((await books.getWorkItem(id))?.state).toBe("awaiting");
  await expect(books.writeBatch({ requestId: "bad", actor: "sync", items: [] })).rejects.toMatchObject({ name: "BatchRejected" });
  await books.close();
  await expect(books.getWorkItem(id)).rejects.toThrow("closed");
});

it("two workers on one file see each other's committed writes", async () => {
  const file = path.join(temp.make(), "books.sqlite");
  const [a, b] = await Promise.all([client.BooksClient.start(file), client.BooksClient.start(file)]);
  const receipts = await Promise.all(
    Array.from({ length: 20 }, (_, i) =>
      (i % 2 ? a : b).writeBatch({ requestId: `para-${String(i).padStart(8, "0")}`, actor: "sync", items: [{ kind: "job", state: "open", source: { provider: "xero", key: `k${i}`, sha256: sha("p") } }] }),
    ),
  );
  expect(new Set(receipts.map((r) => r.outcomes[0]!.id)).size).toBe(20);
  expect((await a.sourceCheck({ provider: "xero", key: "k1", sha256: sha("p") })).state).toBe("unchanged");
  await Promise.all([a.close(), b.close()]);
});
