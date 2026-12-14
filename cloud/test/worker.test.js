import assert from "node:assert/strict";
import { test } from "node:test";
import worker from "../src/worker.js";

const env = { BOOKS: "cancionero-organo", OWNER: "me", ACCESS_TEAM: "team", ACCESS_AUD: "aud", CF_TO_GITHUB_TOKEN: "secret-token" };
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
  for (const id of ["../book", "x.md", "A", "a/b", "", "a-.."]) {
    const r = await call(`/api/song?b=cancionero-organo&id=${encodeURIComponent(id)}`, { token: await jwt() });
    assert.equal(r.status, 400, id);
  }
  const r = await call("/api/push", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", songs: [{ id: "../x", sha: "1", title: "T", body: "" }] } });
  assert.equal(r.status, 400);
  assert.ok(!calls.some(c => c.url.includes("github")));
});

test("a push sent as a cross-site form (not JSON) is refused before GitHub is called", async () => {
  const r = await call("/api/push", { token: await jwt(), method: "POST", type: "text/plain", body: { b: "cancionero-organo", songs: [{ title: "T", body: "" }] } });
  assert.equal(r.status, 415);
  assert.ok(!calls.some(c => c.url.includes("github")));
});

test("a link that is not a web address is refused before GitHub is called", async () => {
  const r = await call("/api/push", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", songs: [{ title: "T", body: "", link: "javascript:alert(1)" }] } });
  assert.equal(r.status, 400);
  assert.ok(!calls.some(c => c.url.includes("github")));
});

// GraphQL answers: the branch head, then the book at that commit
const REPO = "https://api.github.com/repos/me/cancionero-organo/git";
function fakeGithub(entries, { refStatus = 200 } = {}) {
  const sent = [];
  const saved = globalThis.fetch;
  globalThis.fetch = async (url, init = {}) => {
    const body = init.body && JSON.parse(init.body);
    if (url === "https://api.github.com/graphql") {
      sent.push({ url, body });
      if (body.query.includes("defaultBranchRef")) {
        return Response.json({ data: { repository: { defaultBranchRef: { name: "main", target: { oid: "c1", tree: { oid: "t1" } } } } } });
      }
      // songs/ names and ids; texts only for the songs asked for (s0, s1, …)
      const repository = { book: { text: "title: Órgano\n" }, tags: null, songs: { entries: entries.map(({ name, oid }) => ({ name, oid })) } };
      for (const [alias, expression] of Object.entries(body.variables).filter(([a]) => /^s\d+$/.test(a))) {
        repository[alias] = entries.find(e => expression === `c1:songs/${e.name}`)?.object ?? null;
      }
      return Response.json({ data: { repository } });
    }
    if (String(url).startsWith(REPO)) {
      sent.push({ url, method: init.method, body });
      if (url === `${REPO}/trees`) return Response.json({ sha: "t2" });
      if (url === `${REPO}/commits`) return Response.json({ sha: "c2" });
      if (url === `${REPO}/refs/heads/main`) return Response.json({}, { status: refStatus });
    }
    return saved(url, init);
  };
  return { sent, restore: () => { globalThis.fetch = saved; } };
}

const XML = "---\ntitle: X\n---\n\nla\n";

test("a song changed since it was read is not overwritten: 409, nothing written", async () => {
  const gh = fakeGithub([{ name: "x.md", oid: "new", object: { text: XML } }]);
  try {
    const r = await call("/api/push", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", songs: [{ id: "x", sha: "old", title: "X", body: "la" }] } });
    assert.deepEqual(r, { status: 409, data: { error: "X: changed elsewhere, reload it" } });
    assert.ok(!gh.sent.some(c => c.method === "POST" && c.url.startsWith(REPO)));
  } finally {
    gh.restore();
  }
});

test("several songs go in one commit on the head read; two new ones get different names", async () => {
  const gh = fakeGithub([{ name: "ave_maria_popular.md", oid: "a", object: { text: "---\ntitle: Ave María\n---\n\nla\n" } },
    { name: "x.md", oid: "s1", object: { text: XML } }]);
  try {
    const r = await call("/api/push", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", songs: [
      { id: "x", sha: "s1", title: "X", body: "la", link: "https://open.spotify.com/track/1" },
      { title: "Ave María", autor: "", tags: {}, body: "la\r\n" },
      { title: "Ave María", body: "mi" },
    ] } });
    assert.equal(r.status, 200);
    assert.deepEqual(r.data.saved.map(s => s.id), ["x", "ave_maria_popular_2", "ave_maria_popular_3"]);
    assert.ok(!JSON.stringify(r.data).includes("secret-token"));
    assert.equal(gh.sent.find(c => c.body?.variables?.songs)?.body.variables.songs, "c1:songs");
    const tree = gh.sent.find(c => c.url === `${REPO}/trees`).body;
    assert.equal(tree.base_tree, "t1");
    assert.deepEqual(tree.tree.map(t => [t.path, t.content]), [
      ["songs/x.md", '---\ntitle: X\nlink: "https://open.spotify.com/track/1"\n---\nla'],
      ["songs/ave_maria_popular_2.md", "---\ntitle: Ave María\n---\n\nla\n"],
      ["songs/ave_maria_popular_3.md", "---\ntitle: Ave María\n---\n\nmi\n"],
    ]);
    const commit = gh.sent.find(c => c.url === `${REPO}/commits`).body;
    assert.deepEqual(commit.parents, ["c1"]);
    assert.equal(commit.message, "Edit 3 songs\n\nUpdate X\nAdd Ave María\nAdd Ave María");
    const ref = gh.sent.find(c => c.url === `${REPO}/refs/heads/main`).body;
    assert.deepEqual(ref, { sha: "c2" }); // never forced
  } finally {
    gh.restore();
  }
});

test("a branch that moved during the push is not overwritten: 409", async () => {
  const gh = fakeGithub([], { refStatus: 422 });
  try {
    const r = await call("/api/push", { token: await jwt(), method: "POST", body: { b: "cancionero-organo", songs: [{ title: "Nueva", body: "la" }] } });
    assert.equal(r.status, 409);
    assert.equal(gh.sent.find(c => c.url === `${REPO}/commits`).body.message, "Add Nueva");
  } finally {
    gh.restore();
  }
});

test("the book list comes from songs.json in one request; a book without it is read song by song", async () => {
  github = {
    "POST https://api.github.com/graphql": { data: { repository: {
      book: { text: "title: Órgano\n" }, tags: null, list: { text: '[{"id": "b", "title": "Beta", "autor": ""},\n{"id": "a", "title": "Álamo", "autor": "X"}]\n' },
    } } },
  };
  let r = await call("/api/book?b=cancionero-organo", { token: await jwt() });
  assert.deepEqual(r.data.songs.map(s => s.id), ["a", "b"]);
  assert.equal(calls.filter(c => c.url.includes("github")).length, 1);

  github = {
    "POST https://api.github.com/graphql": { data: { repository: {
      book: { text: "title: Órgano\n" }, tags: null, list: null,
      songs: { entries: [{ name: "x.md", object: { text: "---\ntitle: Equis\n---\n" } }] },
    } } },
  };
  r = await call("/api/book?b=cancionero-organo", { token: await jwt() });
  assert.deepEqual(r.data.songs, [{ id: "x", title: "Equis", autor: "" }]);
});

test("opening a song is one small GitHub request: the song and the tag files, no other songs", async () => {
  github = {
    "POST https://api.github.com/graphql": { data: { repository: {
      book: { text: "title: Órgano\n" }, tags: { text: "misa:\n  subtags:\n    entrada: Entrada\n" },
      song: { oid: "s1", text: '---\ntitle: X\nlink: "https://youtu.be/a"\nsong_tags:\n  misa: [entrada]\n---\n\nla\n' },
    } } },
  };
  const r = await call("/api/song?b=cancionero-organo&id=x", { token: await jwt() });
  assert.equal(r.status, 200);
  assert.deepEqual({ ...r.data, body: undefined }, { id: "x", sha: "s1", title: "X", autor: "", capo: "", link: "https://youtu.be/a", tags: { misa: ["entrada"] }, body: undefined });
  assert.equal(calls.filter(c => c.url.includes("github")).length, 1);
});
