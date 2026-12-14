// Online song editor: the page (public/) and /api/*, which reads song files in the book repos
// on GitHub and commits a batch of them as one commit. Every /api call needs a valid Cloudflare Access JWT.
import { ID_RE, bookInfo, editSong, freeName, readSong, songFile, songName, songTags, splitFrontmatter } from "./song.js";

class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const json = (data, status = 200) => Response.json(data, { status, headers: { "Cache-Control": "no-store" } });

// ---------- Cloudflare Access ----------

const certs = new Map(); // team -> JWKs
async function accessKey(team, kid) {
  for (const refresh of [false, true]) {
    if (refresh || !certs.has(team)) {
      const r = await fetch(`https://${team}.cloudflareaccess.com/cdn-cgi/access/certs`);
      certs.set(team, r.ok ? (await r.json()).keys || [] : []);
    }
    const key = certs.get(team).find(k => k.kid === kid);
    if (key) return key;
  }
  return null;
}

const b64url = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")),
  c => c.charCodeAt(0));
const part = s => JSON.parse(new TextDecoder().decode(b64url(s)));

export async function verifyAccess(request, env) {
  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!token || !env.ACCESS_TEAM || !env.ACCESS_AUD) return false;
  try {
    const [h, p, s] = token.split(".");
    const header = part(h), payload = part(p);
    if (header.alg !== "RS256") return false;
    const jwk = await accessKey(env.ACCESS_TEAM, header.kid);
    if (!jwk) return false;
    const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    const signed = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64url(s), new TextEncoder().encode(`${h}.${p}`));
    const now = Date.now() / 1000;
    return signed && [].concat(payload.aud).includes(env.ACCESS_AUD) && payload.exp > now
      && !(payload.nbf > now + 60) && payload.iss === `https://${env.ACCESS_TEAM}.cloudflareaccess.com`;
  } catch {
    return false;
  }
}

// ---------- GitHub ----------

async function github(env, path, init = {}) {
  return fetch(`https://api.github.com${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${env.CF_TO_GITHUB_TOKEN}`, Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "cancionero-editor",
    },
  });
}

async function githubJson(env, path, init) {
  const r = await github(env, path, init);
  if (!r.ok) throw new HttpError(r.status === 404 ? 404 : 502, `GitHub: ${r.status} ${(await r.json().catch(() => ({}))).message || ""}`);
  return r.json();
}


const graphql = (env, query, variables) => githubJson(env, "/graphql", { method: "POST", body: JSON.stringify({ query, variables }) });

// One GraphQL request at commit `rev`: book.yaml, tags.yaml and the other files asked for ({alias: path}),
// plus, if `tree`, the songs/ entries (`tree` is their fields, e.g. "name oid"). The REST trees API has no file texts.
async function readFiles(env, b, rev, files = {}, tree = "") {
  const blobs = { book: "book.yaml", tags: "tags.yaml", ...files };
  const vars = Object.fromEntries(Object.entries(blobs).map(([alias, path]) => [alias, `${rev}:${path}`]));
  const query = `query($owner: String!, $name: String!${Object.keys(vars).map(a => `, $${a}: String!`).join("")}${tree ? ", $songs: String!" : ""}) {
    repository(owner: $owner, name: $name) {
    ${Object.keys(vars).map(a => `${a}: object(expression: $${a}) { ... on Blob { oid text } }`).join("\n")}
    ${tree ? `songs: object(expression: $songs) { ... on Tree { entries { ${tree} } } }` : ""} } }`;
  const repo = (await graphql(env, query, { owner: env.OWNER, name: b, ...vars, ...(tree && { songs: `${rev}:songs` }) })).data?.repository;
  if (!repo?.book) throw new HttpError(404, `${b} has no book.yaml`);
  return repo;
}

// The song list comes from songs.json, which each book's build writes (builder/build.py song_list)
async function bookList(env, b) {
  let repo = await readFiles(env, b, "HEAD", { list: "songs.json" }), songs;
  try {
    songs = JSON.parse(repo.list.text);
  } catch {
    // shortcut: a book not built since songs.json came in is read song by song; drop once every book has songs.json
    repo = await readFiles(env, b, "HEAD", {}, "name object { ... on Blob { text } }");
    songs = [];
    for (const entry of repo.songs?.entries || []) {
      if (!entry.name.endsWith(".md") || !entry.object?.text) continue;
      try {
        const { meta } = splitFrontmatter(entry.object.text);
        songs.push({ id: entry.name.slice(0, -3), title: String(meta.title ?? "").trim(), autor: String(meta.autor ?? "").trim() });
      } catch { /* unreadable song: left out, as book_songs does */ }
    }
  }
  songs.sort((a, b) => a.title.localeCompare(b.title, "es"));
  return { ...bookInfo(repo.book.text, repo.tags?.text), songs };
}

// What a push needs at commit `rev`: every name in songs/ (for free names; the contents API stops at 1000)
// with its git id, and the texts of only the songs being edited. files: name -> {oid, text?}
async function bookForPush(env, b, rev, ids) {
  const repo = await readFiles(env, b, rev, Object.fromEntries(ids.map((id, i) => [`s${i}`, songPath(id)])), "name oid");
  const files = new Map((repo.songs?.entries || []).map(entry => [entry.name, { oid: entry.oid }]));
  ids.forEach((id, i) => { if (files.has(`${id}.md`)) files.get(`${id}.md`).text = repo[`s${i}`]?.text; });
  return { ...bookInfo(repo.book.text, repo.tags?.text), files };
}

const HEAD_QUERY = `query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) {
  defaultBranchRef { name target { oid ... on Commit { tree { oid } } } } } }`;

// ---------- requests ----------

function checkBook(env, b) {
  if (!String(env.BOOKS || "").split(",").map(s => s.trim()).filter(Boolean).includes(b)) throw new HttpError(403, "book not allowed");
  return b;
}

function songPath(id) {
  if (typeof id !== "string" || !ID_RE.test(id)) throw new HttpError(400, "bad song id");
  return `songs/${id}.md`;
}

// One song plus the book's tag choices in one small GraphQL request (no other song texts)
async function getSong(env, b, id) {
  const repo = await readFiles(env, b, "HEAD", { song: songPath(id) });
  if (typeof repo.song?.text !== "string") throw new HttpError(404, "no such song");
  return { id, sha: repo.song.oid, ...readSong(repo.song.text, bookInfo(repo.book.text, repo.tags?.text).choices) };
}

const str = value => (value == null ? "" : String(value).trim());

const MAX_SONGS = 50; // one push; keeps a push well inside the Workers CPU limit (docs/limits.md)

// A song as sent, checked before GitHub is called
function songFields(input) {
  if (!input || typeof input !== "object") throw new HttpError(400, "each song must be an object");
  if (input.id) songPath(input.id);
  if (input.id && !input.sha) throw new HttpError(400, "an edit needs the sha it was read at");
  const f = { id: input.id, sha: input.sha, title: str(input.title), autor: str(input.autor), capo: str(input.capo), link: str(input.link), body: input.body, tags: input.tags || {} };
  if (!f.title) throw new HttpError(400, "the song needs a title");
  if (typeof f.body !== "string") throw new HttpError(400, "body must be text");
  if (f.link && !/^https?:\/\/\S{1,500}$/.test(f.link)) throw new HttpError(400, `${f.title}: the link must be a web address (https://…)`);
  const tagName = /^[^\n\r/]{1,80}$/; // ids or labels as songs write them; quoted in the YAML when needed
  if (typeof f.tags !== "object" || Array.isArray(f.tags)
    || !Object.entries(f.tags).every(([t, subs]) => tagName.test(t) && Array.isArray(subs) && subs.every(s => typeof s === "string" && tagName.test(s)))) {
    throw new HttpError(400, "tags must be {tag: [subtags]}");
  }
  return f;
}

// The song's new file text; a new song takes a free name, reserved in book.files for the next one
function songText(book, f, today) {
  f.tags = songTags(f.tags, book.choices);
  if (book.strict_tags) {
    const known = new Set(book.choices.map(c => `${c.tag}/${c.sub ?? ""}`));
    const bad = Object.entries(f.tags).flatMap(([t, subs]) => [`${t}/`, ...subs.map(s => `${t}/${s}`)]).find(k => !known.has(k));
    if (bad) throw new HttpError(400, `tag "${bad.replace(/\/$/, "")}" is not in tags.yaml (strict tags)`);
  }
  let text;
  if (f.id) {
    const current = book.files.get(`${f.id}.md`);
    if (!current || current.oid !== f.sha || typeof current.text !== "string") throw new HttpError(409, `${f.title}: changed elsewhere, reload it`);
    text = editSong(current.text, book, f);
  } else {
    f.id = freeName([...book.files.keys()], songName(book, f.title, f.autor));
    songPath(f.id);
    book.files.set(`${f.id}.md`, {});
    text = songFile(book, f, today);
  }
  let check; // the file must read back as the song typed
  try {
    check = readSong(text, book.choices);
  } catch (e) {
    throw new HttpError(400, `${f.title}: the song file would not be valid: ${e.message}`);
  }
  if (check.title !== f.title || JSON.stringify(check.tags) !== JSON.stringify(f.tags)) {
    throw new HttpError(400, `${f.title}: the song would not read back as typed`);
  }
  return text;
}

// Every song in one commit (one site build). Nothing is written unless every song checks out.
async function push(env, input) {
  const b = checkBook(env, input.b);
  if (!Array.isArray(input.songs) || !input.songs.length) throw new HttpError(400, "no songs to push");
  if (input.songs.length > MAX_SONGS) throw new HttpError(400, `at most ${MAX_SONGS} songs per push`);
  const songs = input.songs.map(songFields);
  const ids = songs.filter(f => f.id).map(f => f.id);
  if (new Set(ids).size !== ids.length) throw new HttpError(400, "a song is in the push twice");

  const head = (await graphql(env, HEAD_QUERY, { owner: env.OWNER, name: b })).data?.repository?.defaultBranchRef;
  if (!head) throw new HttpError(404, `${b} has no branch`);
  const book = await bookForPush(env, b, head.target.oid, ids); // the songs as they are in the commit we build on
  const today = new Date().toISOString().slice(0, 10);
  const texts = songs.map(f => [f.id ? "Update" : "Add", songText(book, f, today)]);

  const repo = `/repos/${env.OWNER}/${b}/git`;
  const tree = await githubJson(env, `${repo}/trees`, {
    method: "POST",
    body: JSON.stringify({ base_tree: head.target.tree.oid, tree: songs.map((f, i) => ({ path: songPath(f.id), mode: "100644", type: "blob", content: texts[i][1] })) }),
  });
  const message = songs.length === 1 ? `${texts[0][0]} ${songs[0].title}`
    : `Edit ${songs.length} songs\n\n${songs.map((f, i) => `${texts[i][0]} ${f.title}`).join("\n")}`;
  const commit = await githubJson(env, `${repo}/commits`, { method: "POST", body: JSON.stringify({ message, tree: tree.sha, parents: [head.target.oid] }) });
  // not forced: if the branch moved since we read it, GitHub refuses (422) and nothing is overwritten
  const r = await github(env, `${repo}/refs/heads/${head.name}`, { method: "PATCH", body: JSON.stringify({ sha: commit.sha }) });
  if (r.status === 422) throw new HttpError(409, "the book changed while pushing: push again");
  if (!r.ok) throw new HttpError(502, `GitHub: ${r.status}`);
  return { saved: songs.map(f => ({ id: f.id, title: f.title, autor: f.autor })), actions: `https://github.com/${env.OWNER}/${b}/actions` };
}

async function api(request, env, url) {
  const q = url.searchParams;
  if (request.method === "GET" && url.pathname === "/api/books") {
    return { books: String(env.BOOKS || "").split(",").map(s => s.trim()).filter(Boolean) };
  }
  if (request.method === "GET" && url.pathname === "/api/book") {
    return bookList(env, checkBook(env, q.get("b")));
  }
  if (request.method === "GET" && url.pathname === "/api/song") {
    const b = checkBook(env, q.get("b"));
    return getSong(env, b, q.get("id"));
  }
  if (request.method === "POST" && url.pathname === "/api/push") {
    // a cross-site form can't send application/json without a CORS preflight, which we never answer
    if (!(request.headers.get("Content-Type") || "").startsWith("application/json")) throw new HttpError(415, "send JSON");
    const input = await request.json().catch(() => null);
    if (!input || typeof input !== "object") throw new HttpError(400, "send JSON");
    return push(env, input);
  }
  throw new HttpError(404, "no such API");
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(request);
    if (!(await verifyAccess(request, env))) return json({ error: "forbidden" }, 403);
    try {
      return json(await api(request, env, url));
    } catch (e) {
      if (e instanceof HttpError) return json({ error: e.message }, e.status);
      console.error(e);
      return json({ error: "server error" }, 500);
    }
  },
};
