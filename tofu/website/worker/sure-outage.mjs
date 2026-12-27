const hosts = new Set(["money.arcforge.au", "personal-money.arcforge.au"]);
const protocol = /^\/(?:\.well-known|api|auth|oauth|mcp|register|webhooks?|callbacks?|cdn-cgi|rails)(?:\/|$)/i;

function navigation(request) {
  const url = new URL(request.url);
  const h = request.headers;
  return hosts.has(url.host) && url.protocol === "https:" && request.method === "GET" &&
    h.get("sec-fetch-mode") === "navigate" && h.get("sec-fetch-dest") === "document" &&
    /\btext\/html\b/i.test(h.get("accept") || "") && !h.has("authorization") &&
    !url.search && !url.pathname.includes("%") && !protocol.test(url.pathname);
}

// Inspect only small Cloudflare error pages. Never consume the original stream.
async function disconnected(response) {
  if (![530, 502].includes(response.status) || !response.body ||
      !/^text\/(html|plain)\b/i.test(response.headers.get("content-type") || "")) return false;
  const reader = response.clone().body.getReader();
  let expired = false;
  const deadline = setTimeout(() => {
    expired = true;
    void reader.cancel().catch(() => {});
  }, 1000);
  const decoder = new TextDecoder();
  let body = "";
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (expired) return false;
      if (done) break;
      body += decoder.decode(value, {stream: true});
      if (body.length > 65536) return false;
    }
    body += decoder.decode();
    if (response.status === 502) return body.trim() ===
      "Unable to reach the origin service. The service may be down or it may not be responding to traffic from cloudflared";
    return /^error code: 1033$/i.test(body.trim()) ||
      (/<title>[^<]*Cloudflare Tunnel error[^<]*<\/title>/i.test(body) &&
       /<span[^>]*class="cf-error-code"[^>]*>1033<\/span>/i.test(body));
  } catch {
    return false;
  } finally {
    clearTimeout(deadline);
    if (!expired) void reader.cancel().catch(() => {});
  }
}

export default {
  async fetch(request) {
    const response = await fetch(request, {redirect: "manual"});
    if (!navigation(request) || !(await disconnected(response))) return response;
    return new Response(`<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sure is unavailable</title>
<style>body{background:#f3f6f7;color:#14333b;font:1.1rem/1.6 system-ui;margin:0}
main{max-width:32rem;margin:16vh auto;padding:2rem}h1{line-height:1.15}
a{display:inline-block;margin-top:1rem;padding:.65rem 1.3rem;border-radius:.5rem;
background:#116458;color:white;font-weight:600;text-decoration:none}</style>
<main><strong>Arc Forge</strong><h1>Sure is unavailable</h1>
<p>We can’t reach Sure right now. Wait a minute and try again.</p>
<a href="">Try again</a></main></html>`, {status: 503, headers: {
      "Content-Type": "text/html; charset=utf-8", "Cache-Control": "private, no-store",
      "Retry-After": "60", "Referrer-Policy": "no-referrer",
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
    }});
  },
};
