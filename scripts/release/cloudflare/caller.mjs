import { NAME, requireWindow } from "./check.mjs";

const options = { retries: { limit: 0, delay: "1 second" }, timeout: "2 minutes" };

// A Workflow instance ID selects a fixed operation. It is not a credential.
// Cloudflare authenticates instance creation. No payload fields are used.
export async function invoke(env, event, step) {
  const key = env.CHECK_ID;
  if (typeof key !== "string" || !/^[0-9a-f]{32}$/.test(key)) {
    throw new Error("Controller inactive");
  }
  const statusOnly = event.instanceId === "status-" + key;
  if (!statusOnly && event.instanceId !== "run-" + key) {
    throw new Error("Unknown instance");
  }
  const target = env.CHECK.getByName(NAME);
  if (!statusOnly) {
    await step.do("fixed-check", options, async () => {
      requireWindow(env);
      const result = await target.run();
      if (result?.result !== "verified" || result.id !== key || result.image !== env.APPROVED_IMAGE) {
        throw new Error("Check held");
      }
      return true;
    });
  }
  return step.do("observe-stop", options, async () => {
    const state = await target.status();
    return {
      stopped: state.stopped === true,
      verified: state.stopped === true && state.attempt?.result === "verified"
        && state.attempt.id === key && state.attempt.image === env.APPROVED_IMAGE,
      image: state.attempt?.image ?? null,
    };
  });
}
