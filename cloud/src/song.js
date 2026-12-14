// Pure functions on song files and book settings: ports of importer/songfile.py
// (song_name, free_path, song_file), builder/text.py (slug, humanize),
// builder/tags.py (yaml_text, Taxonomy.load/choices) and builder/songs.py (split_frontmatter, parse_tags).
import yaml from "js-yaml";

export const ID_RE = /^[a-z0-9_-]+$/; // books name files "<group>-<song>" (organo); no "/" or "." so no path escape
const NO_AUTHOR = "popular";

export function slug(text) {
  // Python casefold ~ toLowerCase (+ ß -> ss); accents dropped as strip_accents does (category Mn)
  text = String(text).toLowerCase().replace(/ß/g, "ss").replace(/['’]/g, "");
  return text.normalize("NFD").replace(/\p{Mn}/gu, "").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

export function humanize(id) {
  const text = id.replace(/[_-]/g, " ").trim();
  return text.slice(0, 1).toUpperCase() + text.slice(1);
}

export function yamlValue(text) {
  // shortcut: js-yaml reads YAML 1.2; PyYAML (1.1) also reads yes/no/on/off as booleans, so they are quoted
  // too. Other 1.1-only forms (sexagesimal 1:30, "=") stay plain here; quote them if a title ever needs it.
  try {
    if (!/^(yes|no|on|off)$/i.test(text) && yaml.load(`k: ${text}`)?.k === text) return text;
  } catch { /* not plain YAML: quoted below */ }
  return '"' + text.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"';
}

export function isDefaultAuthor(book, autor) {
  return Boolean(book.default_author) && (autor || "").trim().toLowerCase() === book.default_author.toLowerCase();
}

export function songName(book, title, autor) {
  return isDefaultAuthor(book, autor) ? slug(title) : slug(title) + "_" + slug(autor || NO_AUTHOR);
}

// free_path: names = file names already in songs/ ("x.md")
export function freeName(names, name) {
  const taken = new Set(names);
  let free = name;
  for (let number = 2; taken.has(`${free}.md`); number++) free = `${name}_${number}`;
  return free;
}

function tagLines(tags) {
  const entries = Object.entries(tags || {});
  if (!entries.length) return [];
  return ["song_tags:", ...entries.flatMap(([id, subs]) =>
    subs.length ? [`  ${yamlValue(id)}:`, ...subs.map(sub => `    - ${yamlValue(sub)}`)] : [`  ${yamlValue(id)}: []`])];
}

const fieldLines = {
  title: (book, f) => [`title: ${yamlValue(f.title)}`],
  autor: (book, f) => (f.autor && !isDefaultAuthor(book, f.autor) ? [`autor: ${yamlValue(f.autor)}`] : []),
  capo: (book, f) => (f.capo ? [`capo: ${JSON.stringify(String(f.capo))}`] : []),
  link: (book, f) => (f.link ? [`link: ${JSON.stringify(String(f.link))}`] : []),
  song_tags: (book, f) => tagLines(f.tags),
};

export function normalizeBody(body) {
  return String(body ?? "").replace(/\r\n/g, "\n");
}

// song_file for a new song (title, autor, capo, tags, body); today: "YYYY-MM-DD"
export function songFile(book, f, today) {
  const lines = ["---", ...fieldLines.title(book, f), ...fieldLines.autor(book, f), ...fieldLines.capo(book, f), ...fieldLines.link(book, f)];
  if (book.record_added) lines.push(`added: "${today}"`);
  lines.push(...fieldLines.song_tags(book, f));
  return [...lines, "---", "", normalizeBody(f.body).replace(/^\n+|\n+$/g, ""), ""].join("\n");
}

// split_frontmatter: {meta, lines, end} (lines[end] is the closing ---)
export function splitFrontmatter(text) {
  const lines = text.split("\n");
  if (lines[0].trim() !== "---") throw new Error("file must start with a `---` frontmatter block");
  for (let end = 1; end < lines.length; end++) {
    if (lines[end].trim() === "---") {
      const meta = yaml.load(lines.slice(1, end).join("\n")) ?? {};
      if (typeof meta !== "object" || Array.isArray(meta)) throw new Error("frontmatter must be `key: value` fields");
      return { meta, lines, end };
    }
  }
  throw new Error("frontmatter block is never closed with `---`");
}

// As Taxonomy.resolve finds a written name: itself if listed, else its slug if listed; a free name stays as written
function resolveName(written, listed) {
  written = String(written);
  return listed.has(written) || !listed.has(slug(written)) ? written : slug(written);
}

// parse_tags; tags and subtags in tags.yaml (choices from bookInfo) become their ids so they match the
// tag picker, free ones keep the song's spelling so an edit never renames them
export function songTags(raw, choices = []) {
  if (raw == null) return {};
  if (Array.isArray(raw)) raw = Object.fromEntries(raw.map(tag => [tag, []]));
  if (typeof raw !== "object") throw new Error("song_tags must be a mapping like `misa: [entrada]`");
  const tags = new Set(choices.map(c => c.tag));
  return Object.fromEntries(Object.entries(raw).map(([written, subs]) => {
    const tag = resolveName(written, tags);
    const listed = new Set(choices.filter(c => c.tag === tag && c.sub).map(c => c.sub));
    return [tag, [].concat(subs ?? []).map(sub => resolveName(sub, listed))];
  }));
}

const text = value => (value == null ? "" : String(value).trim());

export function readSong(content, choices = []) {
  const { meta, lines, end } = splitFrontmatter(content);
  return {
    title: text(meta.title), autor: text(meta.autor), capo: text(meta.capo), link: text(meta.link),
    tags: songTags(meta.song_tags, choices), body: lines.slice(end + 1).join("\n"),
  };
}

// Key order song_file writes; a missing field goes after the ones before it
const ORDER = ["title", "key", "autor", "capo", "link", "added", "song_tags"];
const isKeyLine = line => /^[^\s#-]/.test(line);

function blockOf(head, name) {
  const start = head.findIndex(line => line.startsWith(`${name}:`));
  if (start < 0) return null;
  let end = start + 1;
  while (end < head.length && !isKeyLine(head[end])) end++;
  return [start, end];
}

// An edited song: only title/autor/capo/link/song_tags change (when their value changed);
// every other line of the frontmatter and the body stay as written (CRLF -> LF).
export function editSong(content, book, f) {
  const { meta, lines, end } = splitFrontmatter(content);
  const head = lines.slice(1, end);
  const unchanged = {
    title: text(meta.title) === f.title,
    autor: text(meta.autor) === f.autor || (!meta.autor && isDefaultAuthor(book, f.autor)),
    capo: text(meta.capo) === f.capo,
    link: text(meta.link) === (f.link ?? ""),
    song_tags: JSON.stringify(songTags(meta.song_tags, book.choices)) === JSON.stringify(songTags(f.tags, book.choices)),
  };
  for (const name of ["title", "autor", "capo", "link", "song_tags"]) {
    if (unchanged[name]) continue;
    const block = blockOf(head, name);
    let at = block ? block[0] : 0;
    if (!block) {
      for (const before of ORDER.slice(0, ORDER.indexOf(name))) at = Math.max(at, blockOf(head, before)?.[1] ?? 0);
    }
    head.splice(at, block ? block[1] - block[0] : 0, ...fieldLines[name](book, f));
  }
  return ["---", ...head, lines[end], normalizeBody(f.body)].join("\n");
}

// book.yaml + tags.yaml texts -> what the page needs
export function bookInfo(bookYaml, tagsYaml) {
  const settings = yaml.load(bookYaml || "") || {};
  const choices = [];
  for (const [id, spec] of Object.entries(yaml.load(tagsYaml || "") || {})) {
    const label = String(spec?.label || humanize(String(id)));
    choices.push({ tag: String(id), sub: null, label });
    for (const [sub, value] of Object.entries(spec?.subtags || {})) {
      const subLabel = typeof value === "object" && value ? value.label || humanize(String(sub)) : String(value);
      choices.push({ tag: String(id), sub: String(sub), label: `${label}: ${subLabel}` });
    }
  }
  return {
    title: settings.title ?? "", default_author: settings.default_author ?? null,
    strict_tags: settings.strict_tags === true, record_added: settings.record_added === true, choices,
  };
}
