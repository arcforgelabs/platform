// Worker-thread entry. All of one organisation's SQLite work runs here, so it
// never blocks the Gateway's main thread (the Knowledge pattern).
import { parentPort, workerData } from "node:worker_threads";
import { Books, type BatchInput, type SourceRef } from "./books.js";
import type { BooksOp, FromWorker, ToWorker } from "./protocol.js";

const { file } = workerData as { file: string };
const books = Books.open(file);

// The only operations the main thread may request.
const operations: Record<BooksOp, (input: never) => unknown> = {
  sourceCheck: (input: SourceRef) => books.sourceCheck(input),
  writeBatch: (input: BatchInput) => books.writeBatch(input),
  getWorkItem: (input: { id: string }) => books.getWorkItem(input.id),
  history: (input: { id: string }) => books.history(input.id),
  openInbox: () => books.openInbox(),
};

parentPort!.on("message", (message: ToWorker | { close: true }) => {
  if ("close" in message) {
    books.close();
    parentPort!.close();
    return;
  }
  let reply: FromWorker;
  try {
    const run = operations[message.op];
    if (!run) throw new Error(`Unknown books operation: ${message.op}`);
    reply = { id: message.id, ok: true, value: run(message.input as never) };
  } catch (error) {
    const e = error instanceof Error ? error : new Error(String(error));
    reply = { id: message.id, ok: false, name: e.name === "Error" ? e.constructor.name : e.name, message: e.message };
  }
  parentPort!.postMessage(reply);
});
parentPort!.postMessage({ ready: true });
