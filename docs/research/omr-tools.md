# Research: OMR tools and apps we can use (Audiveris and others)

Date: 2026-11-30. Follows `sheet-music-to-notation.md`; free OpenRouter VLMs are ruled out
(`docs/experiments/sheet-music-to-abc/`: 7-16% pitches handwritten, 3-29% on two printed pages).

## Goal and criteria

- **Objective:** a tool that turns a **printed** song page (PDF, scan or photo) into editable
  notation (MusicXML, then `melody:` ABC via `xml2abc`), cheaper than Claude doing it by eye.
- **Success:** >= 99% pitches/durations on our pages after a few minutes of fixing; runs on the
  M1 Mac; free or cheap; ideally batch from the command line.
- **Out of scope:** handwritten staffs: no tool claims them; Claude stays (previous report).

## Findings

### Why a small OMR tool can beat a big VLM

Pitch is a measured position (which line/space, ~10-15 px apart). OMR finds the staff lines
and measures each notehead against them; VLMs cut the image into ~14 px patches and describe it,
and were trained on very little notation paired with ABC/MusicXML. They read text (chord names,
lyrics) well, which is why nemotron returned the chord names as the melody.

### Shortcut: PDFs made by notation software need no OMR

`veni-veni-emmanuel-traditional-latin-chant.pdf` was exported by MuseScore 2.3.2: noteheads are
glyphs of the `MScore` font with exact coordinates (50 black heads `U+E12D`, 9 half `U+E12C`, ...),
staff lines are 184 vector drawings (measured, `scratch/omr/printed/pdf_glyphs.py`). Pitch =
head y against the lines, duration = head type + stems/flags/dots: an exact read, no ML. Works
only for "born-digital" PDFs (MuseScore, LilyPond, Finale, Sibelius exports), not scans or
photos. Often the source file itself is on musescore.com (assumed for this one).

### Audiveris (free, local; the engine behind MuseScore's "Import PDF")

- 5.11.0 (Jul 2026), AGPL. macOS arm64 DMG, unsigned ("Open Anyway"), **bundles its own Java**.
  From source: JDK 25+ and Gradle. https://audiveris.github.io/audiveris/_pages/tutorials/install/binaries
- CLI: `Audiveris -batch -export -output DIR page.png|page.pdf` writes `.mxl` (compressed
  MusicXML) and `.omr`. https://audiveris.github.io/audiveris/_pages/guides/advanced/cli
  The handbook doesn't document the CLI from the Mac bundle; running
  `Audiveris.app/Contents/MacOS/Audiveris` from a copied .app (no /Applications install) is assumed.
- Lyrics/text via Tesseract; language data is downloaded on first launch (GUI), else set by a
  `-constant`. Chord names: not confirmed. Input: 300 dpi (400 for small print), interline ~20 px.
  https://audiveris.github.io/audiveris/_pages/main/scanning
- Accuracy: no published figures; handbook says "still imperfect", hence its built-in editor.
  MuseScore forum: fine on simple scores, fails on dense multi-staff ones.

### Open-source models (local, Python)

| tool | install on M1 | output | lyrics/chords | accuracy (OMR-NED, lower is better; authors' benchmark) |
|---|---|---|---|---|
| homr (AGPL) | `uvx --from 'homr[cpu]' homr img`, Python 3.11/3.12 | MusicXML | no | 12.7% SMB, 14.0% polish-scores |
| Copisteria | not checked | ? | ? | 17.2% SMB, 20.8% polish |
| Transcoda (2026) | not checked | ? | ? | 50.1% SMB (10 pages), 23.8% polish |
| oemer (MIT) | `pip install oemer`; last release Oct 2023, README points to homr | MusicXML | no | 38% SMB (10 pages) |
| SMT / SMT++ (MIT) | research code, CUDA, piano-trained | **kern | no | 78% polish (fails out of domain) |
| LEGATO (MIT, ICLR 2026) | weights on HF (`guangyangmusic/legato`), tested on CUDA only; MPS untested | ABC | not verified | claims 48% less OMR-NED than prior best |

Source for the numbers: https://github.com/liebharc/homr/blob/main/Benchmark.md (homr's own
benchmark: piano/classical scores, not lead sheets). Audiveris is not in that table.

### Apps and services (MusicXML export)

| app | price | MusicXML export | lyrics/chords | independent view |
|---|---|---|---|---|
| MuseScore "Import PDF" (musescore.com, runs Audiveris) | free, ~1/day (unofficial) | via MuseScore | as Audiveris | forum: mixed, jobs stuck |
| PlayScore 2 (iPhone/iPad; Mac M1 as iPad app) | Professional £59.99/yr (PDF import + MusicXML) | Pro only | claimed yes | Scoring Notes 2021: "very accurate with notes"; no editor |
| Soundslice | free 1 page/32 bars/month; Plus $50/yr | Plus (likely) | not tested | forum anecdotes only |
| SmartScore 64 Pro | ~$399 (2021) | yes | yes, exported well | Scoring Notes: "lives up to its claims" |
| PhotoScore Ultimate | ~$249 (2021) | yes | largely complete | Scoring Notes: strongest overall (2021) |
| ScanScore | ~$179 (2021), no free plan | yes | hit-or-miss | ranked least accurate of four (2021) |

https://www.scoringnotes.com/reviews/a-review-of-optical-music-recognition-software/ (2021;
a Dec 2024 update exists, not read). No numeric head-to-head anywhere.

## Options

| Option | Quality | Cost | Effort | Risks |
|---|---|---|---|---|
| 1. Born-digital PDF reader (glyphs + staff lines → ABC) | Exact where it applies (measured: the glyphs are there) | free | Small-medium: one script | Only MuseScore/LilyPond-style PDFs; font maps differ per program |
| 2. Audiveris CLI → .mxl → `xml2abc` | Unmeasured; best free engine for scans | free | Small: DMG + wrapper | Unsigned app; lyrics need OCR data; chords unsure |
| 3. homr → MusicXML → `xml2abc` | ~87% on classical (claimed); no lyrics | free | Small: separate Python 3.12 env | AGPL; drops lyrics/chords |
| 4. PlayScore 2 Pro or Soundslice Plus | Good per old review; unmeasured on ours | £60 or $50/yr | Manual, no batch | Subscription; vendor claims |
| 5. LEGATO | Best on paper, ABC out | free | Large: CUDA-tested research code on M1 | May not run on MPS/CPU in reasonable time |

## Recommendation

1. **Audiveris first**: free, local, batch, bundled Java, reads lyrics; install the arm64 DMG
   (your call: it lives outside `~/Documents/programs`, or run it from a copied .app in scratch).
2. **homr as the second engine** on the same pages (needs a Python 3.12 env; cancionero's is 3.14).
3. **Born-digital PDFs**: build the exact glyph reader only if many of the new songs come as
   MuseScore/LilyPond PDFs; otherwise just look for the source file online.
4. Paid apps only if 1-2 fail on our pages; PlayScore 2 Pro (iPad) is the cheapest well-reviewed one.
   Skip LEGATO, oemer, SMT unless everything else fails.

## Open questions

- How many of the new songs are printed vs handwritten, and how many are born-digital PDFs?
- Does Audiveris read chord names, and Spanish lyrics with the Spanish Tesseract data?
- Does the Audiveris CLI run from the .app bundle without installing it?

## Proposed experiment

- **Compare:** Audiveris 5.11 CLI vs homr (CPU); optionally the glyph reader on Veni Veni.
- **Data:** the two printed pages in `scratch/omr/printed/` (references `ref_*.abc`), plus 4-6
  printed pages from `himnos_canticos_responsorios_padrenuestros.pdf` or other new songs,
  transcribed by Claude as reference. Render scans at 300 dpi.
- **Scoring:** `.mxl` → `xml2abc` (or music21) → `printed.py`'s scorer: pitch and duration
  accuracy, key right; plus lyrics recovered (y/n), chords recovered (y/n), seconds per page,
  minutes to fix in MuseScore.
- **Cost:** free, no API calls; installs ~30 min; ~2 h total.
