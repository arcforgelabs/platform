import { createHmac, randomBytes, randomUUID } from "node:crypto";
import { dispatchGatewayMethod } from "openclaw/plugin-sdk/gateway-method-runtime";
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";

const methodPrefix = "robo-local-browser.";
const turnLifetime = 15 * 60_000;
const pollTimeout = 20_000;
const actionTimeout = 10_000;

function record(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : null;
}

function identifier(value) {
  return typeof value === "string" && /^[\w-]{1,128}$/.test(value);
}

function parseAction(input) {
  const value = record(input);
  switch (value?.kind) {
    case "inspect":
      return { kind: "inspect" };
    case "click":
      if (Number.isFinite(value.x) && value.x >= 0 && Number.isFinite(value.y) && value.y >= 0) {
        return { kind: "click", x: value.x, y: value.y };
      }
      throw new Error("Click needs x and y from the current page inspection.");
    case "type":
      if (typeof value.text === "string" && value.text.length > 0 && value.text.length <= 4_000) {
        return { kind: "type", text: value.text };
      }
      throw new Error("Type needs between 1 and 4,000 characters.");
    default:
      throw new Error("Choose inspect, click, or type.");
  }
}

function result(value) {
  return { content: [{ type: "text", text: JSON.stringify(value) }], details: value };
}

function requestContext(client) {
  if (!client?.connId || !client.connectionSignal || client.connectionSignal.aborted) {
    throw new Error("Open a signed-in desktop window before using the local browser.");
  }
  return { id: client.connId, signal: client.connectionSignal };
}

export default definePluginEntry({
  id: "arcforgelabs-robo-local-browser",
  name: "Linux Desktop Browser",
  description: "Use the visible Linux desktop WebKit tab in an admitted chat turn.",
  register(api) {
    const runKey = randomBytes(32);
    const turns = new Map();

    function close(turn, message) {
      if (turn.closed) {
        return;
      }
      turn.closed = true;
      turn.connection.signal.removeEventListener("abort", turn.disconnect);
      turn.poll?.(null);
      turn.pending?.finish(null, new Error(message));
    }

    function activeTurn(id, client) {
      const connection = requestContext(client);
      const turn = turns.get(id);
      if (!turn || turn.closed || turn.connection.id !== connection.id) {
        throw new Error("This desktop browser turn is closed.");
      }
      return turn;
    }

    api.registerGatewayMethod(
      methodPrefix + "send",
      async ({ client, params, respond }) => {
        const connection = requestContext(client);
        const chat = record(params.chat);
        const tabId = params.tabId;
        if (!chat || !identifier(chat.idempotencyKey) || !identifier(tabId) ||
            typeof chat.sessionKey !== "string" || !chat.sessionKey ||
            chat.toolBindings !== undefined || chat.intent !== undefined ||
            chat.queueMode === "steer" || typeof chat.message !== "string" ||
            /^[!/]/.test(chat.message.trimStart())) {
          throw new Error("This message cannot use a local browser tab.");
        }
        // The stock chat RPC uses its idempotency key as the run ID. Issue
        // our own before dispatch so a caller cannot claim an existing run.
        const id = createHmac("sha256", runKey)
          .update(JSON.stringify([chat.sessionKey, chat.idempotencyKey]))
          .digest("hex");
        const previous = turns.get(id);
        if (previous) {
          // A retry recovers the stock result. It never transfers browser control.
          const response = await previous.response;
          respond(response.ok, response.payload, response.error);
          return;
        }
        if (turns.size >= 1024) {
          throw new Error("The local browser has too many recent turns. Try again later.");
        }
        const disconnect = () => close(turn, "The desktop browser disconnected.");
        const turn = {
          id,
          connection,
          sessionKey: chat.sessionKey,
          tabId,
          disconnect,
          closed: false,
        };
        setTimeout(() => {
          close(turn, "The desktop browser turn expired.");
          turns.delete(id);
        }, turnLifetime).unref();
        turns.set(id, turn);
        connection.signal.addEventListener("abort", disconnect, { once: true });
        try {
          turn.response = Promise.resolve().then(() =>
            dispatchGatewayMethod("chat.send", { ...chat, idempotencyKey: id }));
          const response = await turn.response;
          if (!response.ok || response.payload?.runId !== id) {
            close(turn, "OpenClaw did not start the desktop browser turn.");
          }
          respond(response.ok, response.payload, response.error);
        } catch (error) {
          close(turn, "OpenClaw could not start the desktop browser turn.");
          throw error;
        }
      },
      { scope: "operator.write" },
    );

    api.registerGatewayMethod(
      methodPrefix + "poll",
      async ({ client, params }) => {
        const turn = activeTurn(params.runId, client);
        if (turn.poll) {
          throw new Error("The desktop already has a browser poll pending.");
        }
        const deliver = (pending) => {
          const leaseMs = pending.deadline - Date.now();
          if (leaseMs <= 0) {
            pending.expire();
            return null;
          }
          pending.delivered = true;
          return { id: pending.id, action: pending.action, tabId: turn.tabId, deadline: pending.deadline, leaseMs };
        };
        if (turn.pending && !turn.pending.delivered) {
          return deliver(turn.pending);
        }
        return await new Promise((resolve) => {
          function finish(pending) {
            clearTimeout(timer);
            turn.poll = undefined;
            resolve(pending ? deliver(pending) : null);
          }
          const timer = setTimeout(() => finish(null), pollTimeout);
          timer.unref();
          turn.poll = finish;
        });
      },
      { scope: "operator.write" },
    );

    api.registerGatewayMethod(
      methodPrefix + "claim",
      ({ client, params }) => {
        const turn = activeTurn(params.runId, client);
        const pending = turn.pending;
        if (!pending?.delivered || pending.id !== params.id || pending.claimed) {
          throw new Error("This desktop browser action is no longer pending.");
        }
        const leaseMs = pending.deadline - Date.now();
        if (leaseMs <= 0) {
          pending.expire();
          throw new Error("This desktop browser action expired.");
        }
        pending.claimed = true;
        return { leaseMs, deadline: pending.deadline };
      },
      { scope: "operator.write" },
    );

    api.registerGatewayMethod(
      methodPrefix + "reply",
      ({ client, params }) => {
        const turn = activeTurn(params.runId, client);
        const pending = turn.pending;
        if (!pending?.claimed || pending.id !== params.id) {
          throw new Error("This desktop browser action is no longer pending.");
        }
        if (pending.deadline <= Date.now()) {
          pending.expire();
          throw new Error("This desktop browser action expired.");
        }
        pending.finish(params.result);
        return { ok: true };
      },
      { scope: "operator.write" },
    );

    api.registerGatewayMethod(
      methodPrefix + "close",
      ({ client, params }) => {
        const turn = activeTurn(params.runId, client);
        close(turn, "The desktop browser turn ended.");
        return { ok: true };
      },
      { scope: "operator.write" },
    );

    api.registerTool(
      (ctx) => ({
        name: "local_browser",
        description: "Inspect, click, or type in the visible WebKit tab bound to this desktop chat turn. Use inspect first and use its coordinates. Use the regular browser tool for VPS browsing.",
        parameters: {
          type: "object",
          additionalProperties: false,
          required: ["kind"],
          properties: {
            kind: { type: "string", enum: ["inspect", "click", "type"] },
            x: { type: "number", minimum: 0 },
            y: { type: "number", minimum: 0 },
            text: { type: "string", maxLength: 4000 },
          },
        },
        async execute(_callId, input, signal) {
          const action = parseAction(input);
          ctx.assertInvocationCurrent?.();
          const turn = turns.get(ctx.runId);
          if (!turn || turn.closed || turn.connection.signal.aborted || ctx.sessionKey !== turn.sessionKey) {
            throw new Error("This turn has no local browser tab. Open the tab in the Linux desktop chat and send a new message.");
          }
          signal?.throwIfAborted();
          if (turn.pending) {
            throw new Error("Wait for the current local browser action to finish.");
          }
          const reply = await new Promise((resolve, reject) => {
            function finish(value, error) {
              clearTimeout(timer);
              signal?.removeEventListener("abort", aborted);
              turn.pending = undefined;
              if (error) {
                reject(error);
              } else {
                resolve(value);
              }
            }
            const aborted = () => finish(null, new Error("The browser action was cancelled."));
            const expire = () => finish(null, new Error(
              "The desktop did not confirm the action. Inspect the tab before retrying.",
            ));
            const timer = setTimeout(expire, actionTimeout);
            timer.unref();
            signal?.addEventListener("abort", aborted, { once: true });
            const pending = {
              id: randomUUID(), action, finish, expire, delivered: false, deadline: Date.now() + actionTimeout,
            };
            turn.pending = pending;
            turn.poll?.(pending);
          });
          if (reply?.ok !== true) {
            throw new Error(typeof reply?.error === "string" ? reply.error : "The local browser action failed.");
          }
          return result(action.kind === "inspect" ? { page: reply.page } : { ok: true });
        },
      }),
      { name: "local_browser", optional: true },
    );
  },
});
