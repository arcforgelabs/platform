import { DurableObject, WorkerEntrypoint } from "cloudflare:workers";
import { check, NAME } from "./check.mjs";

// Only an approved private service binding can invoke the fixed RPC.
// No HTTP handler, arbitrary arguments, deployment secrets or customer data.
export default class Compatibility extends WorkerEntrypoint {
  run() {
    return this.env.CHECK.getByName(NAME).run();
  }

  status() {
    return this.env.CHECK.getByName(NAME).status();
  }
}

export class ConsoleCheck extends DurableObject {
  async run() {
    try {
      return await check(this.ctx, this.env);
    } catch {
      throw new Error("Console check held. Read status before any further action.");
    }
  }

  async status() {
    return {
      attempt: this.ctx.storage.kv.get("attempt") ?? null,
      stopped: this.ctx.container.running === false && await this.ctx.container.inspect() === null,
    };
  }
}
