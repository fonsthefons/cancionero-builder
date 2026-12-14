// CPU the Worker's bookList fallback (a book without songs.json) spends parsing each book's song headers (Workers Free: 10 ms per request).
// Run: node cloud/tools/book_cpu.mjs   (reads the local clones in ../hymn_books). See docs/limits.md.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { splitFrontmatter } from "../src/song.js";

const ROOT = new URL("../../../hymn_books/", import.meta.url).pathname;
for (const b of ["cancionero", "cancionero-hakuna", "cancionero-pagano", "cancionero-liturgia", "cancionero-organo"]) {
  if (!existsSync(ROOT + b + "/songs")) continue;
  const texts = readdirSync(ROOT + b + "/songs").filter(n => n.endsWith(".md")).map(n => readFileSync(`${ROOT}${b}/songs/${n}`, "utf8"));
  const bytes = texts.reduce((s, t) => s + t.length, 0);
  const parse = () => texts.forEach(t => { try { splitFrontmatter(t); } catch { /* left out, as the Worker does */ } });
  for (let i = 0; i < 3; i++) parse(); // warm up
  const runs = [];
  for (let i = 0; i < 5; i++) {
    const t0 = performance.now();
    parse();
    runs.push(performance.now() - t0);
  }
  console.log(`${b}: ${texts.length} songs, ${(bytes / 1e6).toFixed(2)} MB, parse ${Math.min(...runs).toFixed(1)}-${Math.max(...runs).toFixed(1)} ms`);
}
