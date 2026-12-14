import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { bookInfo, editSong, freeName, readSong, songFile, songName, yamlValue } from "../src/song.js";

// Made by scratch/cloud_fixtures.py from Python's song_name / song_file
const fixtures = JSON.parse(readFileSync(new URL("./fixtures.json", import.meta.url), "utf8"));

for (const c of fixtures) {
  test(`new song as Python writes it: ${c.case}`, () => {
    assert.equal(songName(c.book, c.fields.title, c.fields.autor), c.name);
    assert.equal(songFile(c.book, c.fields, c.today), c.text);
  });
}

test("free name skips names already taken", () => {
  assert.equal(freeName(["a.md", "a_2.md", "b.md"], "a"), "a_3");
  assert.equal(freeName(["b.md"], "a"), "a");
});

test("YAML 1.1 booleans are quoted as PyYAML needs", () => {
  assert.equal(yamlValue("Yes"), '"Yes"');
  assert.equal(yamlValue("Hola"), "Hola");
});

const OLD = [
  "---",
  "title: 'Pescador'",
  "key: G",
  "capo: \"2\"",
  "song_tags:",
  "  Misa:",
  "  - Entrada",
  "melody: |",
  "  K:G",
  "",
  "  GAB",
  "semitono: {stress: {hola: 2}}",
  "---",
  "",
  "[G]Hola   ",
  "  amigo  ",
  "",
].join("\n");

test("an edit with nothing changed gives the file back as it was", () => {
  const choices = [{ tag: "misa", sub: null }, { tag: "misa", sub: "entrada" }];
  const song = readSong(OLD, choices);
  assert.deepEqual(song.tags, { misa: ["entrada"] }); // tags.yaml tags as their ids, for the picker
  assert.equal(editSong(OLD, { choices }, song), OLD);
  assert.equal(editSong(OLD, {}, readSong(OLD)), OLD);
});

test("free tags keep the song's spelling when other tags change", () => {
  const song = readSong(OLD.replace("  Misa:\n  - Entrada", "  Pasión: []\n  Primer ciclo: []"));
  assert.deepEqual(song.tags, { "Pasión": [], "Primer ciclo": [] });
  const text = editSong(OLD, {}, { ...song, tags: { ...song.tags, adviento: [] } });
  assert.match(text, /song_tags:\n {2}Pasión: \[\]\n {2}Primer ciclo: \[\]\n {2}adviento: \[\]\n/);
  assert.deepEqual(readSong(text).tags, { "Pasión": [], "Primer ciclo": [], adviento: [] });
});

test("an edit changes only title, autor, capo and tags; other keys and the body stay as typed", () => {
  const body = "\r\n[C]Nuevo   \r\n  texto  \r\n";
  const text = editSong(OLD, { default_author: "Kiko" },
    { title: "Pescador: de hombres", autor: "Cesáreo", capo: "", tags: { misa: ["entrada", "comunion"] }, body });
  assert.equal(text, [
    "---",
    'title: "Pescador: de hombres"',
    "key: G",
    "autor: Cesáreo",
    "song_tags:",
    "  misa:",
    "    - entrada",
    "    - comunion",
    "melody: |",
    "  K:G",
    "",
    "  GAB",
    "semitono: {stress: {hola: 2}}",
    "---",
    "\n[C]Nuevo   \n  texto  \n",
  ].join("\n"));
});

test("a link goes after capo, reads back, and can be removed", () => {
  const text = editSong(OLD, {}, { ...readSong(OLD), link: "https://youtu.be/a:b" });
  assert.match(text, /capo: "2"\nlink: "https:\/\/youtu.be\/a:b"\nsong_tags:/);
  assert.equal(readSong(text).link, "https://youtu.be/a:b");
  assert.equal(editSong(text, {}, { ...readSong(text), link: "" }), OLD);
});

test("the default author is not written", () => {
  const text = editSong(OLD, { default_author: "Kiko" }, { ...readSong(OLD), autor: "kiko" });
  assert.equal(text, OLD);
});

test("book settings and tag choices", () => {
  const info = bookInfo("title: Órgano\nstrict_tags: true\n",
    "misa:\n  label: Misa\n  subtags:\n    entrada: Entrada\n    ciclo: {label: Ciclo, pill: C}\nmaria:\n");
  assert.equal(info.strict_tags, true);
  assert.equal(info.record_added, false);
  assert.deepEqual(info.choices, [
    { tag: "misa", sub: null, label: "Misa" },
    { tag: "misa", sub: "entrada", label: "Misa: Entrada" },
    { tag: "misa", sub: "ciclo", label: "Misa: Ciclo" },
    { tag: "maria", sub: null, label: "Maria" },
  ]);
});
