// node --test tofu/docs-site/worker/ — a fake R2 bucket, no network.
import { test } from "node:test";
import assert from "node:assert/strict";
import router, { cleanPath } from "./router.mjs";

function bucket(files) {
  const object = (key, withBody) => {
    if (!(key in files)) return null;
    const o = { key, size: files[key].length, httpEtag: `"${key}"` };
    if (withBody) o.body = files[key];
    return o;
  };
  return {
    async head(key) { return object(key, false); },
    async get(key, options = {}) {
      const o = object(key, true);
      const inm = options.onlyIf?.get?.("If-None-Match");
      if (o && inm && inm === o.httpEtag) delete o.body;
      return o;
    },
  };
}

const env = {
  DOCS_BUCKET: bucket({
    "index.html": "<h1>home</h1>",
    "404.html": "<h1>missing</h1>",
    "flow/index.html": "<h1>flow</h1>",
    "flow/data-model/index.html": "<h1>dm</h1>",
    "flow/data-model.md": "# dm",
    "assets/site.css": "body{}",
    "pagefind/pagefind.js": "x",
    "llms.txt": "docs",
  }),
};

const get = (path, init) => router.fetch(new Request(`https://docs.arcforge.au${path}`, init), env);

test("/ serves index.html", async () => {
  const r = await get("/");
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("Content-Type"), "text/html; charset=utf-8");
  assert.equal(r.headers.get("Cache-Control"), "public, max-age=300");
  assert.equal(await r.text(), "<h1>home</h1>");
});

test("a folder route serves its index.html", async () => {
  const r = await get("/flow/data-model/");
  assert.equal(r.status, 200);
  assert.equal(await r.text(), "<h1>dm</h1>");
});

test("a folder without its slash redirects to it, keeping the query", async () => {
  const r = await get("/flow/data-model?x=1");
  assert.equal(r.status, 308);
  assert.equal(r.headers.get("Location"), "https://docs.arcforge.au/flow/data-model/?x=1");
});

test("files get their own type and cache", async () => {
  const css = await get("/assets/site.css");
  assert.equal(css.headers.get("Content-Type"), "text/css; charset=utf-8");
  assert.equal(css.headers.get("Cache-Control"), "public, max-age=3600");
  assert.equal(css.headers.get("X-Content-Type-Options"), "nosniff");
  const md = await get("/flow/data-model.md");
  assert.equal(md.headers.get("Content-Type"), "text/markdown; charset=utf-8");
  assert.equal((await get("/llms.txt")).headers.get("Content-Type"), "text/plain; charset=utf-8");
});

test("a missing page is the site's 404 page, not cached", async () => {
  const r = await get("/nope/");
  assert.equal(r.status, 404);
  assert.equal(r.headers.get("Cache-Control"), "no-store");
  assert.equal(await r.text(), "<h1>missing</h1>");
  assert.equal((await get("/missing.css")).status, 404);
});

test("HEAD has headers and no body", async () => {
  const r = await get("/flow/", { method: "HEAD" });
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("Content-Length"), String("<h1>flow</h1>".length));
  assert.equal(await r.text(), "");
});

test("a matching If-None-Match gets 304", async () => {
  const r = await get("/flow/", { headers: { "If-None-Match": '"flow/index.html"' } });
  assert.equal(r.status, 304);
  assert.equal(r.headers.get("ETag"), '"flow/index.html"');
});

test("only GET and HEAD", async () => {
  const r = await get("/", { method: "POST", body: "x" });
  assert.equal(r.status, 405);
  assert.equal(r.headers.get("Allow"), "GET, HEAD");
});

test("plain http redirects to https", async () => {
  const r = await router.fetch(new Request("http://docs.arcforge.au/flow/"), env);
  assert.equal(r.status, 308);
  assert.equal(r.headers.get("Location"), "https://docs.arcforge.au/flow/");
});

test("paths that can never name an object are 404", async () => {
  for (const p of ["/%2e%2e/secret", "/a//b", "/%zz", "/a%5cb", "/a/%2e/b"]) {
    assert.equal((await get(p)).status, 404, p);
  }
  assert.equal(cleanPath("/flow/"), "/flow/");
  assert.equal(cleanPath("/a/../b"), null);
});

test("no bucket binding is 503", async () => {
  const r = await router.fetch(new Request("https://docs.arcforge.au/"), {});
  assert.equal(r.status, 503);
});
