import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "../src/worker.js";

const env = { BOOKS: "cancionero-organo", OWNER: "me", ACCESS_TEAM: "team", ACCESS_AUD: "aud", GITHUB_TOKEN: "secret-token" };
const ISS = "https://team.cloudflareaccess.com";
const pair = await crypto.subtle.generateKey(
  { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
  true, ["sign", "verify"]);
const jwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "k1" };

// GitHub answers by URL; every call is recorded
let calls = [];
let github = {};
globalThis.fetch = async (url, init = {}) => {
  calls.push({ url: String(url), method: init.method || "GET" });
  if (url === `${ISS}/cdn-cgi/access/certs`) return Response.json({ keys: [jwk] });
  const answer = github[`${init.method || "GET"} ${url}`];
  return answer ? Response.json(answer) : new Response("{}", { status: 404 });
};

const b64url = bytes => Buffer.from(bytes).toString("base64url");
async function jwt(claims = {}) {
  const head = b64url(JSON.stringify({ alg: "RS256", kid: "k1" }));
  const body = b64url(JSON.stringify({ aud: ["aud"], iss: ISS, exp: Date.now() / 1000 + 600, ...claims }));
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", pair.privateKey, new TextEncoder().encode(`${head}.${body}`));
  return `${head}.${body}.${b64url(sig)}`;
}

async function call(path, { token, method = "GET", body, type = "application/json" } = {}) {
  calls = [];
  const headers = token ? { "Cf-Access-Jwt-Assertion": token } : {};
  if (body) headers["Content-Type"] = type;
  const r = await worker.fetch(new Request(`https://editor.example${path}`, { method, headers, body: body && JSON.stringify(body) }), env);
  return { status: r.status, data: await r.json() };
}

test("a request without the Access JWT gets 403", async () => {
  assert.equal((await call("/api/books")).status, 403);
});

test("a JWT that is forged, for another app or expired gets 403", async () => {
  const good = await jwt();
  assert.equal((await call("/api/books", { token: good.slice(0, -4) + "AAAA" })).status, 403);
  assert.equal((await call("/api/books", { token: await jwt({ aud: ["other"] }) })).status, 403);
  assert.equal((await call("/api/books", { token: await jwt({ exp: Date.now() / 1000 - 1 }) })).status, 403);
});

test("a valid JWT lists the books", async () => {
  assert.deepEqual(await call("/api/books", { token: await jwt() }), { status: 200, data: { books: ["cancionero-organo"] } });
});

test("a book outside BOOKS is rejected before GitHub is called", async () => {
  const r = await call("/api/song?b=cancionero&id=x", { token: await jwt() });
  assert.equal(r.status, 403);
  assert.ok(!calls.some(c => c.url.includes("github")));
});

test("a bad song path is rejected before GitHub is called", async () => {
  for (const id of ["../book", "x.md", "A", "a/b", ""]) {
    const r = await call(`/api/song?b=cancionero-organo&id=${encodeURIComponent(id)}`, { token: await jwt() });
    assert.equal(r.status, 400, id);
  }
  const r = await call("/api/save", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", id: "../x", sha: "1", title: "T", body: "" } });
  assert.equal(r.status, 400);
  assert.ok(!calls.some(c => c.url.includes("github")));
});

test("a save sent as a cross-site form (not JSON) is refused before GitHub is called", async () => {
  const r = await call("/api/save", { token: await jwt(), method: "POST", type: "text/plain", body: { b: "cancionero-organo", title: "T", body: "" } });
  assert.equal(r.status, 415);
  assert.ok(!calls.some(c => c.url.includes("github")));
});

test("a song changed since it was read is not overwritten: 409", async () => {
  github = {
    "POST https://api.github.com/graphql": { data: { repository: { book: { text: "title: Órgano\n" }, tags: null, songs: { entries: [] } } } },
    "GET https://api.github.com/repos/me/cancionero-organo/contents/songs/x.md": {
      sha: "new", content: Buffer.from("---\ntitle: X\n---\n\nla\n").toString("base64"),
    },
  };
  const r = await call("/api/save", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", id: "x", sha: "old", title: "X", body: "la" } });
  assert.deepEqual(r, { status: 409, data: { error: "changed elsewhere, reload" } });
  assert.ok(!calls.some(c => c.method === "PUT"));
});

test("a new song is committed with an Add message, and the token stays out of the answer", async () => {
  let put;
  github = {
    "POST https://api.github.com/graphql": { data: { repository: { book: { text: "title: Órgano\n" }, tags: null, songs: { entries: [] } } } },
    "GET https://api.github.com/repos/me/cancionero-organo/contents/songs": [{ name: "ave_maria_popular.md" }],
  };
  const saved = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    if (init.method === "PUT") {
      put = { url, body: JSON.parse(init.body) };
      return Response.json({ content: { sha: "s2" } });
    }
    return saved(url, init);
  };
  try {
    const r = await call("/api/save", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", title: "Ave María", autor: "", tags: {}, body: "la\r\n" } });
    assert.equal(r.status, 200);
    assert.equal(r.data.id, "ave_maria_popular_2");
    assert.ok(!JSON.stringify(r.data).includes("secret-token"));
    assert.equal(put.url, "https://api.github.com/repos/me/cancionero-organo/contents/songs/ave_maria_popular_2.md");
    assert.equal(put.body.message, "Add Ave María");
    assert.equal(put.body.sha, undefined);
    assert.equal(Buffer.from(put.body.content, "base64").toString(), "---\ntitle: Ave María\n---\n\nla\n");
  } finally {
    globalThis.fetch = saved;
  }
});
