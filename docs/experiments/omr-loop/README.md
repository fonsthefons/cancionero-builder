# Experiment: Audiveris as the note reader for printed scores (omr-loop, S1-S4)

Date: 2026-11-30. Plan: `PROGRESS.md` "Plan: omr-loop". Research: `docs/research/omr-tools.md`.

## Setup

- Audiveris 5.11.0 (arm64 DMG, Java bundled) copied to `scratch/omr/audiveris/Audiveris.app`; OCR data
  (full `tesseract-ocr/tessdata` spa, lat, eng: the legacy engine needs them, `tessdata_fast` fails) in
  `scratch/omr/audiveris/tessdata`. Install steps in PROGRESS.md's run log (S1).
- `audiveris.py [PAGE.png...]`: runs Audiveris on each page (skips pages already done; joins the movements
  Audiveris splits a page into at an indented system), then scores it. `score.py REF.abc CAND.(mxl|musicxml|abc)`:
  per-voice pitch and duration similarity (1 - edit distance / length), key, time, lyrics (verse 1 syllables),
  chords (root + m/7; Spanish names mapped); `score.py selftest`. Standard library only.
- Pages (`scratch/omr/pages/`, references `*.ref.abc` transcribed by Claude without seeing Audiveris output,
  doubts in `*.doubts.md`): 2 lead sheets the user gave (Veni Veni: born-digital PDF at 300 dpi; Bendigamos:
  768x1024 web image upscaled 3x) and 4 pages of the scanned organ songbook `organo/Cancionero-Organo.pdf`.

## Result

| page | kind | voices | notes ref/got | pitch | duration | key | time | lyrics | chords | s/page |
|---|---|---|---|---|---|---|---|---|---|---|
| veni_veni | clean PDF | 1 | 59/59 | 100% | 100% | ok | ok | 94% | 60% | ~10 |
| bendigamos | web image ×3 | 1 | 114/104 | 90% | 77% | ok | ok | 79% | 84% | ~10 |
| organo_281 Éste es el día | scan | 1 | 22/22 | 95% | 100% | ok | ok | 35% | 0% | 7 |
| organo_153 Resucitó el Señor | scan | 1 | 49/44 | 90% | 82% | ok | ok | 63% | 0% | 10 |
| organo_152 Pascua | scan | 2 on one staff | 110/101 | 71% | 74% | ok | ok | 41% | 0% | 9 |
| organo_151 Quédate y vela | scan | 2 on one staff | 40/36 | 65% | 80% | ok | ok | 0% | 0% | 7 |

(notes include rests; "got" counts what Audiveris produced.)

- **Clean print, one voice: near perfect.** Veni Veni is exact on notes and rhythm.
- **Scans, one voice: 90-95% pitches**, rhythm 82-100%; misses are dropped/merged notes, not wrong keys.
- **Two voices on one staff: 65-71%.** Audiveris drops notes and mis-splits the voices (p.152 came out with 3).
- **Chords on the organ book: 0%.** Its chords are Spanish ("Rem", "Fa#m"); Audiveris only knows letter
  names, so it reads them as text or not at all. On Veni Veni the F#m chords came out as lyric text "Fjim".
- **Lyrics: 35-94%,** low on scans (faint print, hyphenation).
- Speed ~10 s per page, free, local. The reference has its own doubts (`*.doubts.md`: a few bars on p.152, p.153).

**Gate (≥ 90% pitches on every page): not met.** Single-voice pages pass or sit on the line (90-100%);
the two-voice scans fail. Per the plan, S5-S9 (checks, render-and-compare, candidates, free-VLM vote, OCR
fallback) were not built. See PROGRESS.md for the options this leaves.
