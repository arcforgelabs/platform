// Serves the open core docs site (arcforgelabs/docs) from the R2 bucket bound
// as DOCS_BUCKET. It is the same design as upstream's openclaw-docs-router
// (openclaw/docs CLOUDFLARE.md), cut down to what this site needs: one
// locale, and trailing-slash routes, so /flow/ is flow/index.html.
//
// R2 cannot serve /flow/ as flow/index.html by itself; that is why a Worker
// is in front at all. Only GET and HEAD; nothing here writes to the bucket.

const TYPES = {
  html: "text/html; charset=utf-8",
  css: "text/css; charset=utf-8",
  js: "text/javascript; charset=utf-8",
  mjs: "text/javascript; charset=utf-8",
  json: "application/json; charset=utf-8",
  md: "text/markdown; charset=utf-8",
  txt: "text/plain; charset=utf-8",
  xml: "application/xml; charset=utf-8",
  svg: "image/svg+xml",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  webp: "image/webp",
  ico: "image/x-icon",
  woff2: "font/woff2",
  woff: "font/woff",
  wasm: "application/wasm",
};

// Pages, Markdown copies and llms.txt change on each docs push; the rest
// (CSS, scripts, images, the Pagefind index) may be cached longer.
const SHORT_CACHE = "public, max-age=300";
const LONG_CACHE = "public, max-age=3600";

const SECURITY_HEADERS = {
  "Strict-Transport-Security": "max-age=31536000",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "SAMEORIGIN",
  "Referrer-Policy": "strict-origin-when-cross-origin",
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 308);
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      return text(405, "Method not allowed\n", { Allow: "GET, HEAD" });
    }
    if (!env.DOCS_BUCKET) return text(503, "Docs storage is not bound\n");

    const path = cleanPath(url.pathname);
    if (path === null) return notFound(env, request);

    const key = path.endsWith("/") ? `${path}index.html`.slice(1) : path.slice(1);
    const object = await read(env, request, key);
    if (object) return objectResponse(request, key, object);

    // /flow/data-model is the folder /flow/data-model/: send the reader there,
    // so relative links in the page resolve.
    if (!path.endsWith("/") && !lastSegment(path).includes(".")) {
      if (await env.DOCS_BUCKET.head(`${path.slice(1)}/index.html`)) {
        url.pathname = `${path}/`;
        return Response.redirect(url.toString(), 308);
      }
    }
    return notFound(env, request);
  },
};

// The URL path as a bucket path, or null when it can never name an object:
// a bad escape, an empty or dot segment, or a backslash.
export function cleanPath(pathname) {
  let path;
  try {
    path = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (!path.startsWith("/") || path.includes("\\") || path.includes("\0")) return null;
  const segments = path.slice(1).split("/");
  for (let i = 0; i < segments.length; i++) {
    const s = segments[i];
    if (s === "." || s === "..") return null;
    if (s === "" && i !== segments.length - 1) return null;
  }
  return path;
}

function lastSegment(path) {
  return path.slice(path.lastIndexOf("/") + 1);
}

function contentType(key) {
  const dot = key.lastIndexOf(".");
  const ext = dot === -1 ? "" : key.slice(dot + 1).toLowerCase();
  return TYPES[ext] || "application/octet-stream";
}

async function read(env, request, key) {
  if (request.method === "HEAD") return env.DOCS_BUCKET.head(key);
  return env.DOCS_BUCKET.get(key, { onlyIf: request.headers });
}

function objectResponse(request, key, object, status = 200) {
  const type = contentType(key);
  const headers = new Headers(SECURITY_HEADERS);
  headers.set("Content-Type", type);
  headers.set("Cache-Control", /^(text\/html|text\/markdown|text\/plain)/.test(type) ? SHORT_CACHE : LONG_CACHE);
  if (object.httpEtag) headers.set("ETag", object.httpEtag);
  if (object.size !== undefined) headers.set("Content-Length", String(object.size));
  // R2 leaves out the body when the request's If-None-Match already matches.
  if (request.method === "GET" && status === 200 && !("body" in object)) {
    headers.delete("Content-Length");
    return new Response(null, { status: 304, headers });
  }
  const body = request.method === "HEAD" ? null : object.body;
  return new Response(body, { status, headers });
}

async function notFound(env, request) {
  const page = env.DOCS_BUCKET && await (request.method === "HEAD"
    ? env.DOCS_BUCKET.head("404.html")
    : env.DOCS_BUCKET.get("404.html"));
  if (page) {
    const response = objectResponse(request, "404.html", page, 404);
    response.headers.set("Cache-Control", "no-store");
    return response;
  }
  return text(404, "Not found\n");
}

function text(status, body, extra = {}) {
  return new Response(body, {
    status,
    headers: { ...SECURITY_HEADERS, "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", ...extra },
  });
}
