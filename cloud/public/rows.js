// A song body <-> the chord grid's rows. JS port of importer/editor.py rows() (and the
// builder/lyrics.py rules it uses); serialize() is web/editor/editor.js's. test/rows.test.js
// checks the port against Python's output.

const W = "[\\p{L}\\p{N}_]"; // Python's \w (Unicode)
const CHORD_RE = new RegExp(
  `(?<!${W})(` +
  "[A-G][#b]?" +
  "(?:m?(?:maj|min|dim|aug|[sS]us|add|dom)\\d*|m\\d*|\\d+)?" +
  "(?:(?:maj|sus|add)\\d+|[#b]\\d+|\\d+)*" +
  "(?:/[A-G][#b]?(?:m|maj|min|dim|aug|sus|add|dom)?\\d*)?" +
  `)(?!${W})`, "gu");
const SEPARATOR_RE = /^(?:[-|()]+|\(?[xX]\d{1,2}\)?)$/;
const LABEL_RE = /^(\s*(?:intro|solo|final|punteo|outro|out|puente|interludio|flexa)\s*:)(.*)$/i;
const TAB_START_RE = /^[A-Ga-g](?:\|[-\d]|-{2,}(?!-)(?![A-G]))/;
const TAB_DIGITS_RE = /--\d|\d--/;
export const BOLD_MARK = "**";
export const LONG_LINE = 50;

const words = line => line.split(/\s+/).filter(Boolean);
const hasChord = word => { CHORD_RE.lastIndex = 0; return CHORD_RE.test(word); };

function expandTabs(line, width = 2) {
  let out = "";
  for (const ch of line) out += ch === "\t" ? " ".repeat(width - (out.length % width)) : ch;
  return out;
}

export const cleanLine = raw => expandTabs(raw.normalize("NFC").replace(/\xa0/g, " ")).trimEnd();
export const isTablature = word => TAB_START_RE.test(word) || TAB_DIGITS_RE.test(word.replace(CHORD_RE, ""));

export function isChordLine(line) {
  const found = words(line);
  if (!found.length) return false;
  let chord = false;
  for (const word of found) {
    if (hasChord(word) && !isTablature(word)) chord = true;
    else if (!SEPARATOR_RE.test(word)) return false;
  }
  return chord;
}

// [{chords: [[col, name]], lyric}] (lyric null: chords alone), {text} for blank, label and tab lines;
// rows between ** lines get bold: true.
export function rows(body) {
  const found = [];
  let pending = null, kept = false, bold = false;
  const add = row => {
    if (bold && (row.text ?? "x").trim()) row.bold = true;
    found.push(row);
  };
  for (const raw of body.split("\n")) {
    const line = cleanLine(raw);
    if (line.trim() === BOLD_MARK) {
      if (pending !== null) add({ chords: pending, lyric: null });
      pending = null; kept = false; bold = !bold;
      continue;
    }
    const special = !line.trim() || LABEL_RE.test(line) || words(line).some(isTablature);
    const chords = !special && isChordLine(line);
    if (pending !== null && (special || chords)) {
      add({ chords: pending, lyric: null });
      pending = null;
    }
    const keep = chords && raw.includes("\t"); // tabs would move columns: kept as text
    if (keep || special || (kept && !chords)) add({ text: raw });
    else if (chords) pending = [...raw.matchAll(/\S+/g)].map(m => [m.index, m[0]]);
    else {
      add({ chords: pending || [], lyric: raw });
      pending = null;
    }
    kept = keep;
  }
  if (pending !== null) add({ chords: pending, lyric: null });
  return found;
}

export function chordLine(chords) {
  let line = "";
  for (const [col, name] of [...chords].sort((a, b) => a[0] - b[0]))
    line = line.padEnd(line ? Math.max(col, line.length + 1) : col) + name; // keep >= 1 space between chords
  return line;
}

// The ( ) button: G <-> (G), an optional chord as the book shows it.
export const toggleOptional = name => (/^\(.+\)$/.test(name) ? name.slice(1, -1) : `(${name})`);

export const isBlank =row => "text" in row && !row.text.trim();

// Bold rows get a ** line before them and one right after their last line (before any blank lines).
export function serialize(found) {
  const lines = [];
  let bold = false, end = 0; // end: just after the last non-blank line
  for (const row of found) {
    if (!isBlank(row) && !!row.bold !== bold) {
      if (bold) lines.splice(end, 0, BOLD_MARK); else lines.push(BOLD_MARK);
      bold = !bold;
    }
    if ("text" in row) lines.push(row.text);
    else {
      if (row.chords.length) lines.push(chordLine(row.chords));
      if (row.lyric !== null) lines.push(row.lyric);
    }
    if (!isBlank(row)) end = lines.length;
  }
  if (bold) lines.splice(end, 0, BOLD_MARK);
  return lines.join("\n");
}
