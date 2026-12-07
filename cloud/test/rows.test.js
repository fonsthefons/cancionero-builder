import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { isChordLine, rows, serialize, toggleOptional } from "../public/rows.js";

// Made by scratch/rows_fixtures.py from Python's importer/editor.py rows()
const fixtures = JSON.parse(readFileSync(new URL("./rows.json", import.meta.url), "utf8"));

for (const c of fixtures) {
  test(`rows as Python reads them: ${c.case}`, () => assert.deepEqual(rows(c.body), c.rows));
}

test("rows written back give the body (chords, bold verses)", () => {
  const body = "G   D\nHola amigo\n\n**\nC\nestribillo\n**\n\nAm";
  assert.equal(serialize(rows(body)), body);
});

test("a moved or optional chord is written at its column", () => {
  const found = rows("G   D\nHola amigo");
  found[0].chords[1] = [6, toggleOptional("D")];
  assert.equal(serialize(found), "G     (D)\nHola amigo");
  assert.ok(isChordLine("G     (D)")); // the book still reads it as chords
});

test("the ( ) button toggles brackets", () => {
  assert.equal(toggleOptional("Am7"), "(Am7)");
  assert.equal(toggleOptional("(Am7)"), "Am7");
});
