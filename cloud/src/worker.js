// Online song editor: the page (public/) and /api/*, which reads and commits song files
// in the book repos on GitHub. Every /api call needs a valid Cloudflare Access JWT.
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

const decode = b64 => new TextDecoder().decode(Uint8Array.from(atob(b64.replace(/\n/g, "")), c => c.charCodeAt(0)));
function encode(text) {
  let binary = "";
  for (const byte of new TextEncoder().encode(text)) binary += String.fromCharCode(byte);
  return btoa(binary);
}

// book.yaml, tags.yaml and every song's text in one GraphQL request (the REST trees API has no file texts)
const BOOK_QUERY = `query($owner: String!, $name: String!) { repository(owner: $owner, name: $name) {
  book: object(expression: "HEAD:book.yaml") { ... on Blob { text } }
  tags: object(expression: "HEAD:tags.yaml") { ... on Blob { text } }
  songs: object(expression: "HEAD:songs") { ... on Tree { entries { name object { ... on Blob { text } } } } } } }`;

async function readBook(env, b) {
  const data = await githubJson(env, "/graphql", {
    method: "POST", body: JSON.stringify({ query: BOOK_QUERY, variables: { owner: env.OWNER, name: b } }),
  });
  const repo = data.data?.repository;
  if (!repo?.book) throw new HttpError(404, `${b} has no book.yaml`);
  const songs = [];
  for (const entry of repo.songs?.entries || []) {
    if (!entry.name.endsWith(".md") || !entry.object?.text) continue;
    try {
      const { meta } = splitFrontmatter(entry.object.text);
      songs.push({ id: entry.name.slice(0, -3), title: String(meta.title ?? "").trim(), autor: String(meta.autor ?? "").trim() });
    } catch { /* unreadable song: left out, as book_songs does */ }
  }
  songs.sort((a, b) => a.title.localeCompare(b.title, "es"));
  const files = (repo.songs?.entries || []).map(entry => entry.name);
  return { ...bookInfo(repo.book.text, repo.tags?.text), songs, files };
}

// ---------- requests ----------

function checkBook(env, b) {
  if (!String(env.BOOKS || "").split(",").map(s => s.trim()).filter(Boolean).includes(b)) throw new HttpError(403, "book not allowed");
  return b;
}

function songPath(id) {
  if (typeof id !== "string" || !ID_RE.test(id)) throw new HttpError(400, "bad song id");
  return `songs/${id}.md`;
}

async function getSong(env, b, id) {
  const file = await githubJson(env, `/repos/${env.OWNER}/${b}/contents/${songPath(id)}`);
  return { file, text: decode(file.content) };
}

const str = value => (value == null ? "" : String(value).trim());

async function save(env, input) {
  const b = checkBook(env, input.b);
  if (input.id) songPath(input.id);
  const f ={ title: str(input.title), autor: str(input.autor), capo: str(input.capo), body: input.body, tags: input.tags || {} };
  if (!f.title) throw new HttpError(400, "the song needs a title");
  if (typeof f.body !== "string") throw new HttpError(400, "body must be text");
  const tagName = /^[^\n\r/]{1,80}$/; // ids or labels as songs write them; quoted in the YAML when needed
  if (typeof f.tags !== "object" || Array.isArray(f.tags)
    || !Object.entries(f.tags).every(([t, subs]) => tagName.test(t) && Array.isArray(subs) && subs.every(s => typeof s === "string" && tagName.test(s)))) {
    throw new HttpError(400, "tags must be {tag: [subtags]}");
  }
  const book = await readBook(env, b);
  f.tags = songTags(f.tags, book.choices);
  if (book.strict_tags) {
    const known = new Set(book.choices.map(c => `${c.tag}/${c.sub ?? ""}`));
    const bad = Object.entries(f.tags).flatMap(([t, subs]) => [`${t}/`, ...subs.map(s => `${t}/${s}`)]).find(k => !known.has(k));
    if (bad) throw new HttpError(400, `tag "${bad.replace(/\/$/, "")}" is not in tags.yaml (strict tags)`);
  }

  let id = input.id, text, sha;
  if (id) {
    if (!input.sha) throw new HttpError(400, "an edit needs the sha it was read at");
    const current = await getSong(env, b, id);
    if (current.file.sha !== input.sha) throw new HttpError(409, "changed elsewhere, reload");
    text = editSong(current.text, book, f);
    sha = input.sha;
  } else {
    id = freeName(book.files, songName(book, f.title, f.autor)); // every name in songs/: the contents API stops at 1000
    songPath(id);
    text = songFile(book, f, new Date().toISOString().slice(0, 10));
  }
  let check; // the file must read back as the song typed
  try {
    check = readSong(text, book.choices);
  } catch (e) {
    throw new HttpError(400, `the song file would not be valid: ${e.message}`);
  }
  if (check.title !== f.title || JSON.stringify(check.tags) !== JSON.stringify(f.tags)) {
    throw new HttpError(400, "the song would not read back as typed");
  }

  const r = await github(env, `/repos/${env.OWNER}/${b}/contents/${songPath(id)}`, {
    method: "PUT",
    body: JSON.stringify({ message: `${sha ? "Update" : "Add"} ${f.title}`, content: encode(text), ...(sha && { sha }) }),
  });
  // 409: the sha moved; 422 on a new file: someone created it meanwhile. Never overwrite.
  if (r.status === 409 || (r.status === 422 && !sha)) throw new HttpError(409, "changed elsewhere, reload");
  if (!r.ok) throw new HttpError(502, `GitHub: ${r.status}`);
  const done = await r.json();
  return { id, sha: done.content.sha, actions: `https://github.com/${env.OWNER}/${b}/actions` };
}

async function api(request, env, url) {
  const q = url.searchParams;
  if (request.method === "GET" && url.pathname === "/api/books") {
    return { books: String(env.BOOKS || "").split(",").map(s => s.trim()).filter(Boolean) };
  }
  if (request.method === "GET" && url.pathname === "/api/book") {
    const { files, ...book } = await readBook(env, checkBook(env, q.get("b")));
    return book;
  }
  if (request.method === "GET" && url.pathname === "/api/song") {
    const b = checkBook(env, q.get("b"));
    const { file, text } = await getSong(env, b, q.get("id"));
    return { id: q.get("id"), sha: file.sha, ...readSong(text, (await readBook(env, b)).choices) };
  }
  if (request.method === "POST" && url.pathname === "/api/save") {
    // a cross-site form can't send application/json without a CORS preflight, which we never answer
    if (!(request.headers.get("Content-Type") || "").startsWith("application/json")) throw new HttpError(415, "send JSON");
    const input = await request.json().catch(() => null);
    if (!input || typeof input !== "object") throw new HttpError(400, "send JSON");
    return save(env, input);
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
