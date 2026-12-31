// Only for the fixed, provider-free compatibility check. No deploy authority.
export const NAME = "console-2059-v1";

export function requireWindow(env) {
  if (typeof env.CHECK_ID !== "string" || !/^[0-9a-f]{32}$/.test(env.CHECK_ID)) {
    throw new Error("Controller inactive");
  }
  const cutoff = env.START_BEFORE;
  const left = Number(cutoff) - Date.now() / 1000;
  if (typeof cutoff !== "string" || !/^[0-9]{10}$/.test(cutoff) ||
      left <= 0 || left > 900) throw new Error("Outside approved window");
}

export async function check(ctx, env) {
  requireWindow(env);
  const id = env.CHECK_ID;
  if (!ctx.id.equals(env.CHECK.idFromName(NAME))) throw new Error("Wrong object");
  const approvedImage = env.APPROVED_IMAGE;
  const container = ctx.container;
  if (typeof approvedImage !== "string" || !/^.+@sha256:[a-f0-9]{64}$/.test(approvedImage)
      || container.images.base !== approvedImage || container.running !== false) {
    throw new Error("Container check not admitted");
  }
  const storage = ctx.storage;
  // Commit before starting. An interrupted check stays held across restarts.
  storage.transactionSync(() => {
    if (storage.kv.get("attempt") !== undefined) throw new Error("Already reserved");
    storage.kv.put("attempt", { id, image: approvedImage, result: "held" });
  });
  await storage.sync();
  let passed = false;
  try {
    requireWindow(env);
    container.start({
      image: approvedImage,
      instance: { vcpu: 1, memoryMib: 4096, diskMb: 8000 },
      enableInternet: false,
    });
    await container.setInactivityTimeout(90000);
    const proc = await container.exec([
      "/usr/local/bin/python", "-IB", "/app/scripts/release/cloudflare/check.py",
    ], { signal: AbortSignal.timeout(75000) });
    const result = await proc.output();
    const info = await container.inspect();
    passed = info?.image === approvedImage && result.exitCode === 0
      && new TextDecoder().decode(result.stdout) === "console-local-2059-ok\n";
  } finally {
    await container.destroy("Console compatibility check ended");
  }
  if (!passed || container.running !== false || await container.inspect() !== null) {
    throw new Error("Check or shutdown incomplete");
  }
  const receipt = { id, image: approvedImage, result: "verified" };
  storage.kv.put("attempt", receipt);
  await storage.sync();
  return receipt;
}
