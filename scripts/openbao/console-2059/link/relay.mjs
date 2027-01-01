const endpoint = "http://console-2059.invalid/release/53078342034/frame";
const format = "application/octet-stream";
const limit = 4259840;
const deny = () => new Response(null, { status: 403 });
async function frame(message) {
  if (message.headers.get("content-type") !== format || !message.body ||
      message.headers.has("content-encoding")) throw Error();
  const stream = message.body.getReader();
  const chunks = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await stream.read();
      if (done) break;
      size += value.length;
      if (size > limit) throw Error();
      chunks.push(value);
    }
    if (!size) throw Error();
    return new Blob(chunks, { type: format });
  } finally {
    await stream.cancel();
  }
}
export async function relay(request, service, deadline) {
  const live = () => Number.isSafeInteger(deadline) && deadline > Date.now() &&
    deadline <= Date.now()+1800000;
  try {
    if (!live() || request.method !== "POST" || request.url !== endpoint) return deny();
    const body = await frame(request);
    if (!live()) return deny();
    const reply = await service.fetch(endpoint, {
      method: "POST", body, redirect: "manual",
      headers: { "Content-Type": format, "Cache-Control": "no-store" },
      signal: AbortSignal.timeout(10000),
    });
    if (reply.status !== 200 || reply.redirected) return deny();
    const data = await frame(reply);
    return live() ? new Response(data, { headers: {
      "Content-Type": format, "Cache-Control": "no-store",
    } }) : deny();
  } catch {
    return deny();
  }
}
