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

## homr (follow-up, same pages)

homr 0.7.1 (`pip install "homr[cpu]"` in its own Python 3.12 venv, `scratch/omr/homr-venv`; models download
into that venv on first run). `homr.py` runs `homr --no-title PAGE` on copies in `scratch/omr/homr/` and
scores them the same way. ~3-6 s per page (32 s for the first, model loading).

| page | voices | pitch: Audiveris → **homr** | duration: Audiveris → **homr** | notes ref/homr | notes |
|---|---|---|---|---|---|
| veni_veni | 1 | 100% → **100%** | 100% → **100%** | 59/59 | |
| bendigamos | 1 | 90% → **100%** | 77% → **100%** | 114/114 | |
| organo_281 | 1 | 95% → **95%** | 100% → **64%** | 22/22 | homr misread the time signature |
| organo_153 | 1 | 90% → **82%** | 82% → **88%** | 49/49 | bars with optional notes in parentheses |
| organo_152 | 2 | 71% → **97%** | 74% → **98%** | 110/110 | |
| organo_151 | 2 | 65% → **98%** | 80% → **98%** | 40/39 | |

- **homr reads notes far better, two voices included** (97-98% where Audiveris had 65-71%).
- **homr reads no lyrics and no chords** (0% everywhere: by design, per its README); Audiveris does (35-94%
  lyrics, letter-name chords only).
- The two engines fail on different pages (153 vs 151/152): where they disagree is a natural flag for the
  loop; the best of the two is ≥ 90% on every page.

## Voting over several readings (follow-up)

Both engines are deterministic: a second run gives the same notes (homr byte-identical; Audiveris differs only
by an embedded date). Different input sizes do give homr different readings. `vote.py` reads each page with
homr at 0.8/0.9/1.0/1.1/1.25× plus Audiveris, then takes a note-by-note majority vote. It aligns every reading
to the reading that agrees most with the others, ROVER-style; `vote.py selftest` checks the voting. Cells show
pitch / duration.

| page | homr 1.0× | Audiveris | vote homr ×5 | vote homr ×5 + Audiveris | wrong among agreed notes | wrong among split notes |
|---|---|---|---|---|---|---|
| bendigamos | 100 / 100 | 90 / 77 | 100 / 100 | 100 / 100 | 0/87 | 0/27 |
| organo_151 | 98 / 98 | 65 / 80 | 98 / 98 | 98 / 98 | 0/28 | 0/11 |
| organo_152 | 97 / 98 | 71 / 74 | 97 / 97 | 97 / 97 | 2/76 | 4/34 |
| organo_153 | 82 / 88 | 90 / 82 | 76 / 78 | **90 / 92** | 0/23 | 6/26 |
| organo_281 | 95 / 64 | 95 / 100 | 95 / 64 | 95 / 64 | 0/12 | 8/10 |
| veni_veni | 100 / 100 | 100 / 100 | 100 / 100 | 100 / 100 | 0/59 | 0/0 |

The "agreed" columns count voted notes on which all 6 readings agreed. "Split" means at least one reading disagreed.

- **Blind voting barely raises accuracy.** It helps only p.153, where homr + Audiveris reach 90/92 against
  82/88 for homr alone. The homr-only vote makes p.153 worse: homr's size variants share its mistakes.
  On p.281 all homr sizes misread the time signature the same way and outvote Audiveris 5 to 1.
- **Agreement is a reliable "accept" signal.** Notes all readings agree on are wrong 2 times in 285 (0.7%).
  Split notes are wrong 18 times in 108 (17%). So the correction loop needs to look only at split notes
  (27% of all notes here); they contain 18 of the 20 wrong notes, and 2 more reference notes are missing.
- Therefore the loop should *decide* split notes with checks: bar duration against the time signature
  (this would catch p.281), render-and-compare, or a VLM pick. Counting votes is not enough.

**Gate (≥ 90% pitches on every page), Audiveris alone: not met.** Single-voice pages pass or sit on the line (90-100%);
the two-voice scans fail. Per the plan, S5-S9 (checks, render-and-compare, candidates, free-VLM vote, OCR
fallback) were not built. See PROGRESS.md for the options this leaves.
