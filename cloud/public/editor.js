// Song editor page: book picker -> song list -> form. Talks only to /api (src/worker.js).
import { currentBody, redo, showBody, toggleText, undo } from "./grid.js";

const $ =id => document.getElementById(id);
let book = null; // /api/book answer + its name
let song = null; // {id, sha} of the song open, null for a new one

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

async function loadBook() {
  status("Loading…");
  const name = $("book").value;
  book = { ...(await api(`/api/book?b=${encodeURIComponent(name)}`)), name };
  $("list").hidden = false;
  $("form").hidden = true;
  showSongs();
  status("");
}

function showSongs() {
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
  $("form-title").textContent = song ? `Edit: ${fields.title}` : "New song";
  $("title").value = fields.title;
  $("autor").value = fields.autor;
  $("autor").placeholder = book.default_author || "";
  $("capo").value = fields.capo;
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
  status("Loading…");
  const data = await api(`/api/song?b=${encodeURIComponent(book.name)}&id=${encodeURIComponent(id)}`);
  song = { id: data.id, sha: data.sha };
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

async function save() {
  if (!$("title").value.trim()) return status("The song needs a title.", true);
  $("save").disabled = true;
  status("Saving…");
  try {
    const sent = { title: $("title").value, autor: $("autor").value, capo: $("capo").value, tags: chosenTags(), body: currentBody() };
    const done = await api("/api/save", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ b: book.name, ...(song && { id: song.id, sha: song.sha }), ...sent }),
    });
    const listed = book.songs.find(s => s.id === done.id);
    if (listed) Object.assign(listed, { title: sent.title.trim(), autor: sent.autor.trim() });
    else book.songs.push({ id: done.id, title: sent.title.trim(), autor: sent.autor.trim() });
    song = { id: done.id, sha: done.sha };
    $("form-title").textContent = `Edit: ${sent.title.trim()}`;
    status("Saved: the site updates in about 2 minutes. ");
    const link = document.createElement("a");
    link.href = done.actions;
    link.target = "_blank";
    link.textContent = "See the build";
    $("status").append(link);
  } catch (e) {
    status(`Not saved: ${e.message}`, true);
  } finally {
    $("save").disabled = false;
  }
}

$("book").onchange = () => loadBook().catch(e => status(e.message, true));
$("find").oninput = showSongs;
$("new").onclick = () => {
  song = null;
  showForm({ title: "", autor: "", capo: "", tags: {}, body: "" });
};
$("back").onclick = () => {
  $("form").hidden = true;
  $("list").hidden = false;
  showSongs();
};
$("save").onclick = save;
$("text-toggle").onclick = toggleText;
$("undo").onclick = undo;
$("redo").onclick = redo;
loadBooks().catch(e => status(e.message, true));
