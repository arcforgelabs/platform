import { WorkerEntrypoint } from "cloudflare:workers";
import { relay } from "./relay.mjs";

export class ConsoleLink extends WorkerEntrypoint {
  fetch(request) {
    return relay(request, this.env.CONSOLE_OWNER, Number(this.env.STOP_AT_MS));
  }
}

export async function attach(ctx) {
  if (ctx.container.running !== false) throw Error("Already running");
  await ctx.container.interceptOutboundHttp("console-2059.invalid", ctx.exports.ConsoleLink);
}
