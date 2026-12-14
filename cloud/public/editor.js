// Song editor page: book picker -> song list -> form. Talks only to /api (src/worker.js).
// Kept songs wait in localStorage (per book) until Push sends them all as one commit.
import { currentBody, redo, showBody, toggleText, undo } from "./grid.js";

const $ =id => document.getElementById(id);
let book = null; // /api/book answer + its name
let song = null; // {key, id?, sha?} of the song open; no id for a new one
let pending = []; // kept songs: {key, id?, sha?, title, autor, capo, link, tags, body}

const pendingKey = () => `editor-pending:${book.name}`;
const storePending = () => localStorage.setItem(pendingKey(), JSON.stringify(pending));

async function api(path, init) {
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `${r.status} ${r.statusText}`);
  return data;
}

function status(text, error = false) {
  $("status").textContent = text;
  $("status").className = error ? "error" : "";
}

// Same as src/song.js slug (the page has no bundler to import it)
const slug = text => String(text).toLowerCase().replace(/ß/g, "ss").replace(/['’]/g, "")
  .normalize("NFD").replace(/\p{Mn}/gu, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
const plain = text => String(text).toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "");

async function loadBooks() {
  const { books } = await api("/api/books");
  $("book").replaceChildren(...books.map(b => new Option(b, b)));
  await loadBook();
}

// The book's last list shows at once (reading it from GitHub takes seconds); the fresh one replaces it when it comes
async function loadBook() {
  const name = $("book").value, cacheKey = `editor-book:${name}`;
  const cached = JSON.parse(localStorage.getItem(cacheKey) || "null");
  if (cached) showBook(cached, name); else status("Loading…");
  const fresh = await api(`/api/book?b=${encodeURIComponent(name)}`);
  localStorage.setItem(cacheKey, JSON.stringify(fresh));
  if ($("book").value !== name) return; // switched book meanwhile
  if (!cached) return showBook(fresh, name);
  book = { ...fresh, name };
  if (!$("list").hidden) showSongs(); // an open form stays as it is
}

function showBook(data, name) {
  book = { ...data, name };
  pending = JSON.parse(localStorage.getItem(pendingKey()) || "[]");
  $("list").hidden = false;
  $("form").hidden = true;
  showSongs();
  status("");
}

function showPending() {
  $("pending-box").hidden = !pending.length;
  $("push").textContent = `Push ${pending.length} song${pending.length === 1 ? "" : "s"}`;
  $("pending").replaceChildren(...pending.map(entry => {
    const row = document.createElement("div");
    row.className = "row";
    const open = document.createElement("button");
    open.textContent = `${entry.id ? "" : "New: "}${entry.title}`;
    open.onclick = () => { song = { key: entry.key, id: entry.id, sha: entry.sha }; showForm(entry); };
    const drop = document.createElement("button");
    drop.textContent = "✕";
    drop.setAttribute("aria-label", `Drop the changes to ${entry.title}`);
    drop.onclick = () => {
      if (!confirm(`Drop your changes to "${entry.title}"?`)) return;
      pending = pending.filter(p => p !== entry);
      storePending();
      showPending();
    };
    row.append(open, drop);
    return row;
  }));
}

function showSongs() {
  showPending();
  const words = plain($("find").value).split(/\s+/).filter(Boolean);
  const found = book.songs.filter(s => words.every(w => plain(`${s.title} ${s.autor}`).includes(w)));
  $("songs").replaceChildren(...found.slice(0, 200).map(s => {
    const button = document.createElement("button");
    button.textContent = s.title;
    const by = document.createElement("span");
    by.textContent = s.autor || book.default_author || "";
    button.append(by);
    button.onclick = () => openSong(s.id).catch(e => status(e.message, true));
    return button;
  }));
}

function tagBox(tag, sub, label, checked) {
  const box = document.createElement("input");
  box.type = "checkbox";
  box.value = sub ? `${tag}/${sub}` : tag;
  box.checked = checked;
  const wrap = document.createElement("label");
  if (sub) wrap.className = "sub";
  wrap.append(box, ` ${label}`);
  return wrap;
}

function showForm(fields) {
  $("form-title").textContent = song.id ? `Edit: ${fields.title}` : fields.title ? `New: ${fields.title}` : "New song";
  $("title").value = fields.title;
  $("autor").value = fields.autor;
  $("autor").placeholder = book.default_author || "";
  $("capo").value = fields.capo;
  $("link").value = fields.link || "";
  showBody(fields.body);
  const has = (tag, sub) => (sub ? (fields.tags[tag] || []).includes(sub) : tag in fields.tags);
  const boxes = book.choices.map(c => tagBox(c.tag, c.sub, c.label, has(c.tag, c.sub)));
  const listed = new Set(book.choices.map(c => (c.sub ? `${c.tag}/${c.sub}` : c.tag)));
  for (const [tag, subs] of Object.entries(fields.tags)) { // the song's tags missing from tags.yaml
    for (const value of [tag, ...subs.map(sub => `${tag}/${sub}`)]) {
      const [t, sub] = value.split("/");
      if (!listed.has(value)) boxes.push(tagBox(t, sub, value, true));
    }
  }
  $("tag-boxes").replaceChildren(...boxes);
  $("more-tags").value = "";
  $("more-tags-label").hidden = book.strict_tags;
  $("list").hidden = true;
  $("form").hidden = false;
  status("");
}

async function openSong(id) {
  const kept = pending.find(p => p.id === id);
  if (kept) {
    song = { key: kept.key, id: kept.id, sha: kept.sha };
    return showForm(kept);
  }
  status("Loading…");
  const data = await api(`/api/song?b=${encodeURIComponent(book.name)}&id=${encodeURIComponent(id)}`);
  song = { key: data.id, id: data.id, sha: data.sha };
  showForm(data);
}

function chosenTags() {
  const tags = {};
  const add = (tag, sub) => {
    tags[tag] ??= [];
    if (sub && !tags[tag].includes(sub)) tags[tag].push(sub);
  };
  for (const box of $("tag-boxes").querySelectorAll("input:checked")) add(...box.value.split("/"));
  for (const typed of $("more-tags").value.split(",")) {
    const [tag, sub] = typed.split("/").map(slug);
    if (tag) add(tag, sub);
  }
  return tags;
}

function backToList() {
  $("form").hidden = true;
  $("list").hidden = false;
  showSongs();
}

// The form goes into the kept songs (replacing its earlier kept version); nothing is sent yet
function keep() {
  if (!$("title").value.trim()) return status("The song needs a title.", true);
  const link = $("link").value.trim();
  if (link && !/^https?:\/\/\S+$/.test(link)) return status("The link must be a web address (https://…).", true);
  const entry = {
    key: song.key, ...(song.id && { id: song.id, sha: song.sha }), title: $("title").value.trim(), autor: $("autor").value.trim(),
    capo: $("capo").value.trim(), link, tags: chosenTags(), body: currentBody(),
  };
  const at = pending.findIndex(p => p.key === entry.key);
  if (at < 0) pending.push(entry); else pending[at] = entry;
  storePending();
  backToList();
  status(`Kept "${entry.title}". Push when you're done.`);
}

async function push() {
  $("push").disabled = true;
  status("Pushing…");
  try {
    const done = await api("/api/push", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ b: book.name, songs: pending.map(({ key, ...fields }) => fields) }),
    });
    for (const s of done.saved) {
      const listed = book.songs.find(x => x.id === s.id);
      if (listed) Object.assign(listed, { title: s.title, autor: s.autor });
      else book.songs.push({ id: s.id, title: s.title, autor: s.autor });
    }
    pending = [];
    storePending();
    showSongs();
    status(`Pushed ${done.saved.length}: the site updates in about 2 minutes. `);
    const link = document.createElement("a");
    link.href = done.actions;
    link.target = "_blank";
    link.textContent = "See the build";
    $("status").append(link);
  } catch (e) {
    status(`Not pushed (your kept songs are still here): ${e.message}`, true);
  } finally {
    $("push").disabled = false;
  }
}

$("book").onchange = () => loadBook().catch(e => status(e.message, true));
$("find").oninput = showSongs;
$("new").onclick = () => {
  song = { key: `new-${Date.now()}` };
  showForm({ title: "", autor: "", capo: "", link: "", tags: {}, body: "" });
};
$("back").onclick = backToList;
$("keep").onclick = keep;
$("push").onclick = push;
$("text-toggle").onclick = toggleText;
$("undo").onclick = undo;
$("redo").onclick = redo;
loadBooks().catch(e => status(e.message, true));
