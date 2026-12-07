// The chord grid: tap a chord line to add a chord, drag a chord to move it, tap it to rename,
// make optional ( ) or delete it. Copied from web/editor/editor.js (chord view, line split/join,
// bold verses, undo) without the semitono parts; Undo/Redo and the ( ) / ✕ buttons are for phones.
import { LONG_LINE, isBlank, rows, serialize, toggleOptional } from "./rows.js";

const $ = id => document.getElementById(id);
// rows: the chord view; body: the song text (rows are only written back into it once something changed: `dirty`)
const song = { rows: [], body: "", dirty: false, textMode: false };

export function showBody(body) {
  song.body = body;
  song.rows = rows(body);
  song.dirty = false;
  resetHistory();
  $("body").value = body;
  // a song opens in the grid; a new one in plain text, to paste or type it
  if (song.textMode === !body.trim()) renderGrid();
  else toggleText();
}

export function currentBody() {
  if (song.textMode) return $("body").value;
  return song.dirty ? serialize(song.rows) : song.body;
}

export function toggleText() {
  if (song.textMode) {
    song.body = $("body").value;
    song.rows = rows(song.body);
    song.dirty = false;
    resetHistory();
    renderGrid();
  } else $("body").value = currentBody();
  song.textMode = !song.textMode;
  $("body").hidden = !song.textMode;
  $("grid").hidden = song.textMode;
  $("grid-tools").hidden = song.textMode;
  $("text-toggle").textContent = song.textMode ? "Chord grid" : "Plain text";
}

function charWidth() {
  const probe = document.createElement("span");
  probe.textContent = "0".repeat(20);
  probe.style.cssText = "position:absolute;visibility:hidden;white-space:pre";
  $("grid").append(probe);
  const width = probe.getBoundingClientRect().width / 20;
  probe.remove();
  return width;
}

// Undo: snapshots of song.rows. `last` is the current state; the bottom of `undo` is the loaded song.
const history = { undo: [], redo: [], last: "[]" };

function resetHistory() { Object.assign(history, { undo: [], redo: [], last: JSON.stringify(song.rows) }); }

function commit() {
  const now = JSON.stringify(song.rows);
  if (now === history.last) return;
  history.undo.push(history.last);
  history.redo.length = 0; // in place: step() holds these arrays
  history.last = now;
}

function step(from, to) {
  commit();
  if (!from.length) return;
  to.push(history.last);
  history.last = from.pop();
  song.rows = JSON.parse(history.last);
  song.dirty = history.undo.length > 0; // back at the loaded song: save its body byte for byte
  renderGrid();
}

export const undo = () => step(history.undo, history.redo);
export const redo = () => step(history.redo, history.undo);

document.addEventListener("keydown", e => {
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z" || song.textMode || $("form").hidden) return;
  if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return; // their own undo
  e.preventDefault();
  if (e.shiftKey) redo(); else undo();
});

function changed() { song.dirty = true; commit(); renderGrid(); }

function smallButton(text, label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  button.setAttribute("aria-label", label);
  button.addEventListener("pointerdown", e => e.preventDefault()); // the input keeps the focus
  button.addEventListener("click", action);
  return button;
}

// A box on a chord line at `col`: Enter or leaving it keeps the name, empty or ✕ removes the chord.
function editChord(line, col, chord) {
  const box = document.createElement("span"), input = document.createElement("input");
  box.className = "chord-box";
  box.style.left = col + "ch";
  input.value = chord ? chord[1] : "";
  input.autocapitalize = "off";
  input.autocomplete = "off";
  input.spellcheck = false;
  let done = false;
  const finish = keep => {
    if (done) return;
    done = true;
    const name = input.value.replace(/\s+/g, "");
    if (!keep || name === (chord ? chord[1] : "")) return box.remove();
    const chords = song.rows[line.dataset.row].chords;
    if (!name) { if (chord) chords.splice(chords.indexOf(chord), 1); }
    else if (chord) chord[1] = name;
    else chords.push([col, name]);
    changed();
  };
  box.append(input,
    smallButton("( )", "Optional (brackets)", () => { if (input.value.trim()) input.value = toggleOptional(input.value.trim()); finish(true); }),
    smallButton("✕", "Delete chord", () => { input.value = ""; finish(true); }));
  box.addEventListener("click", e => e.stopPropagation());
  line.append(box);
  input.focus();
  input.select();
  input.addEventListener("keydown", e => {
    if (e.key === "Enter") finish(true);
    if (e.key === "Escape") finish(false);
  });
  input.addEventListener("blur", () => finish(true));
}

function chordElement(line, chord) {
  const span = document.createElement("span");
  // marks (-, |, (x2)) shown plain, as the book does (builder/lyrics.py SEPARATOR_RE)
  span.className = /^(?:[-|()]+|\(?[xX]\d{1,2}\)?)$/.test(chord[1]) ? "chord sep" : "chord";
  span.tabIndex = 0;
  span.textContent = chord[1];
  span.style.left = chord[0] + "ch";
  span.addEventListener("click", e => e.stopPropagation());
  span.addEventListener("keydown", e => {
    if (e.key !== "Delete" && e.key !== "Backspace") return;
    const chords = song.rows[line.dataset.row].chords;
    chords.splice(chords.indexOf(chord), 1);
    changed();
  });
  span.addEventListener("pointerdown", e => {
    e.preventDefault();
    span.setPointerCapture(e.pointerId);
    const width = charWidth(), startX = e.clientX;
    let col = chord[0];
    const move = m => {
      col = Math.max(0, chord[0] + Math.round((m.clientX - startX) / width)); // snap to characters
      span.style.left = col + "ch";
    };
    const up = () => {
      span.removeEventListener("pointermove", move);
      span.removeEventListener("pointerup", up);
      span.removeEventListener("pointercancel", up);
      if (col === chord[0]) return editChord(line, col, chord);
      chord[0] = col;
      changed();
    };
    span.addEventListener("pointermove", move);
    span.addEventListener("pointerup", up);
    span.addEventListener("pointercancel", up);
  });
  return span;
}

// ---------- splitting and joining lines ----------

function caretOffset(element) {
  const selection = getSelection();
  if (!selection.rangeCount) return null;
  const range = selection.getRangeAt(0), before = document.createRange();
  before.selectNodeContents(element);
  before.setEnd(range.startContainer, range.startOffset);
  return before.toString().length;
}

function focusRow(index, offset) {
  const element = $("grid").querySelector(`[data-edit="${index}"]`);
  if (!element) return;
  element.focus();
  const range = document.createRange(), node = element.firstChild;
  if (node) range.setStart(node, Math.min(offset, node.length)); else range.setStart(element, 0);
  range.collapse(true);
  getSelection().removeAllRanges();
  getSelection().addRange(range);
}

const withBold = (from, row) => (from.bold ? { ...row, bold: true } : row);

// Enter at `at` in row `index`: a lyric's chords from the second part's first letter on go down with it.
function splitRow(index, at) {
  const row = song.rows[index];
  let caret = [index + 1, 0];
  if ("text" in row) {
    song.rows.splice(index, 1, { ...row, text: row.text.slice(0, at) }, withBold(row, { text: row.text.slice(at) }));
  } else if (row.lyric === "" && !row.chords.length) {
    song.rows[index] = { text: "" }; // Enter on an empty line: a verse break
    caret = [index, 0];
  } else {
    const left = row.lyric.slice(0, at).trimEnd(), rest = row.lyric.slice(at);
    const right = rest.trimStart(), start = at + rest.length - right.length;
    if (!left.trim() && right) { // at the start: an empty line above
      song.rows.splice(index, 0, withBold(row, { chords: [], lyric: "" }));
      caret = [index + 1, at];
    } else {
      const moved = right ? row.chords.filter(([col]) => col >= start) : [];
      row.chords = row.chords.filter(chord => !moved.includes(chord));
      row.lyric = left;
      song.rows.splice(index + 1, 0, withBold(row, { chords: moved.map(([col, name]) => [col - start, name]), lyric: right }));
    }
  }
  changed();
  focusRow(...caret);
}

// Backspace at the start of row `index`: joins it to the row above. Returns false when it can't.
function joinRow(index) {
  const row = song.rows[index], above = song.rows[index - 1];
  if (!above) return false;
  let caret;
  if (isBlank(above)) {
    song.rows.splice(index - 1, 1);
    caret = [index - 1, 0];
  } else if ("text" in row && "text" in above) {
    caret = [index - 1, above.text.length];
    above.text += row.text;
    song.rows.splice(index, 1);
  } else if (!("text" in row) && !("text" in above) && above.lyric !== null) {
    const left = above.lyric.trimEnd(), right = row.lyric.trimStart();
    // shortcut: chords of the line above that reach past its lyric push the joined ones right; fine for real songs
    const shift = (left ? left.length + 1 : 0) - (row.lyric.length - right.length);
    above.lyric = left && right ? left + " " + right : left + right;
    above.chords = [...above.chords, ...row.chords.map(([col, name]) => [Math.max(0, col + shift), name])];
    song.rows.splice(index, 1);
    caret = [index - 1, left && right ? left.length + 1 : left.length];
  } else return false;
  changed();
  focusRow(...caret);
  return true;
}

// Lyric and text lines are typed into in place; no re-render while typing so the caret stays put.
function editable(element, store, index) {
  element.contentEditable = "plaintext-only";
  element.spellcheck = false;
  element.dataset.edit = index;
  element.addEventListener("keydown", e => {
    if (e.isComposing) return;
    if (e.key === "Enter") {
      e.preventDefault();
      const range = getSelection().rangeCount && getSelection().getRangeAt(0);
      if (range && !range.collapsed) { range.deleteContents(); store(element.textContent); }
      commit(); // typing so far is its own undo step
      splitRow(index, caretOffset(element) ?? element.textContent.length);
    }
    if (e.key === "Backspace" && getSelection().isCollapsed && caretOffset(element) === 0) {
      commit();
      if (joinRow(index)) e.preventDefault();
    }
  });
  element.addEventListener("input", () => {
    store(element.textContent.replace(/\n/g, ""));
    song.dirty = true;
    element.closest("[data-block]")?.markLong();
  });
  element.addEventListener("blur", commit); // one undo step per line edit
  element.addEventListener("beforeinput", e => { // the browser's own undo (Edit menu, editing commands)
    if (e.inputType === "historyUndo") { e.preventDefault(); undo(); }
    if (e.inputType === "historyRedo") { e.preventDefault(); redo(); }
  });
}

// A verse (rows between blank lines) is made bold or plain as a whole: choruses.
function newVerse(grid) {
  const verse = document.createElement("div"), button = document.createElement("button"), lines = document.createElement("div");
  verse.className = "verse";
  verse.rows = [];
  button.type = "button";
  button.className = "bold-toggle";
  button.textContent = "B";
  button.title = "Bold (chorus) — Cmd/Ctrl+B";
  verse.toggle = () => {
    commit(); // a lyric edit in progress stays its own undo step
    const bold = !verse.rows.every(row => row.bold);
    verse.rows.forEach(row => { if (bold) row.bold = true; else delete row.bold; });
    changed();
  };
  button.addEventListener("click", verse.toggle);
  verse.append(button, lines);
  grid.append(verse);
  return verse;
}

document.addEventListener("keydown", e => {
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "b" || song.textMode) return;
  const verse = e.target.closest && e.target.closest("#grid .verse");
  if (!verse) return;
  e.preventDefault();
  verse.toggle();
});

function renderGrid() {
  const grid = $("grid");
  grid.replaceChildren();
  let verse = null;
  song.rows.forEach((row, index) => {
    const block = document.createElement("div");
    if (isBlank(row)) verse = null;
    else {
      verse = verse || newVerse(grid);
      verse.rows.push(row);
      verse.classList.toggle("bold", verse.rows.every(r => r.bold));
    }
    if ("text" in row) {
      block.className = "text";
      block.textContent = row.text;
      editable(block, value => { row.text = value; }, index);
    } else {
      const line = document.createElement("div");
      line.className = "chords";
      line.dataset.row = index;
      const end = Math.max(...row.chords.map(([col, name]) => col + name.length), (row.lyric || "").length);
      line.style.width = Math.max(end + 4, 24) + "ch";
      row.chords.forEach(chord => line.append(chordElement(line, chord)));
      line.addEventListener("click", e => {
        if (e.target !== line) return;
        editChord(line, Math.floor((e.clientX - line.getBoundingClientRect().left) / charWidth()), null);
      });
      block.append(line);
      if (row.lyric !== null) {
        const lyric = document.createElement("div");
        lyric.className = "lyric";
        lyric.textContent = row.lyric;
        editable(lyric, value => { row.lyric = value; }, index);
        block.append(lyric);
      }
    }
    // as the build's long-lines warning (builder/lyrics.py LONG_LINE)
    block.dataset.block = index;
    block.markLong = () => block.classList.toggle("too-long", Math.max(
      ("text" in row ? row.text : row.lyric || "").trimEnd().length,
      ...(row.chords || []).map(([col, name]) => col + name.length)) > LONG_LINE);
    block.markLong();
    (verse ? verse.lastChild : grid).append(block);
  });
}
