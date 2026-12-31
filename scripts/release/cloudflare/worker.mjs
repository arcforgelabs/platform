import { DurableObject, WorkflowEntrypoint } from "cloudflare:workers";
import { check } from "./check.mjs";
import { invoke } from "./caller.mjs";

export class Compatibility extends WorkflowEntrypoint {
  async run(event, step) {
    return invoke(this.env, event, step);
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
