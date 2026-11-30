# Research: sheet music (PDF/image) to ABC without Claude

Date: 2026-11-30

## Goal and criteria

- **Objective:** turn a page (PDF or photo) of a song's staff into the `melody:` ABC the
  book draws with abcjs, using a local model or a free OpenRouter model instead of Claude.
- **Success:** on songs we already have, a candidate gets >= 90% of pitches right
  (note-sequence edit distance) and >= 80% of durations, parses in abcjs with 0 warnings,
  and needs at most a few fixes per song in the melody editor.
- **Constraints:** free; local machine is an Apple M1 with 16 GB RAM, no NVIDIA GPU
  (pdf-worker `docs/ocr-plan.md:24`); OpenRouter free tier is 20 req/min and 50 req/day
  (1,000/day after 10 credits bought).
- **Questions:** how did Claude do it? What is the best free/local path? Is it good enough
  for the handwritten tonos.pdf staffs, or only for printed scores?

## Findings

### How Claude did it (measured from the repo)

There is no OMR code. Claude Code agents transcribed the staffs by eye, with tooling:

- Pages were rendered and cropped per staff (`scratch/crop_pdf.py`, `scratch/liturgia/b1..`),
  and `scratch/staff_guides.py` finds the 5 staff lines and draws a labelled guide on every
  line and space (A3–G5), upscaled 3x. That turns "which line is this note on" into reading
  a label, the hardest part for a vision model.
  (PROGRESS.md:1465-1467)
- The material is simple: monophonic melodies, few bars, one staff, chords as letters.
- Independent cross-checks: the PDF's guitar tab gives each note a second reading;
  `scratch/liturgia/check_all.py` checked every fret against the written note (0 problems,
  PROGRESS.md:1149-1150). Where they disagreed the agent noted it and reasoned it out
  (`scratch/liturgia/transcription-notes-b1.md`: e.g. a "3" read as "5" because the head sits
  in the A4 space). abcjs render checks: 0 warnings (PROGRESS.md:1414).
- Doubts were written down, and the user reviewed (review pages in `scratch/liturgia/review*`).
- Known misses: key signature doubtful in one song (PROGRESS.md:1111), tab drift with ties
  (PROGRESS.md:688).

So the quality comes from a frontier vision model **plus** an agent loop: zoom, pitch guides,
a second source (tab, chord letters, lyrics syllables to count notes), written doubts,
human review. The model alone, on a whole page, would do much worse (next section).

### What the outside evidence says (web)

- **No benchmark gives per-model note accuracy for Claude/GPT/Gemini/Qwen-VL on ABC.**
  MusiXQA (arXiv 2506.23009) reports GPT-4o and PaliGemma2 "struggle" on full-page OMR;
  only a fine-tuned Phi-3 did better. WildScore (2509.04744) is music reasoning, not
  transcription. (assumed: small free VLMs are worse than Claude here.)
- **Dedicated OMR:** Sheet Music Transformer, in the Sheet Music Benchmark (2506.10488):
  monophonic ~94% (OMR-NED), piano ~57%, on printed scores. Audiveris (AGPL, Java bundled,
  runs on macOS, exports MusicXML, OCRs lyrics) is the mature printed-score tool. homr and
  oemer (photo → MusicXML) exist; no Apple Silicon numbers.
- **MusicXML → ABC:** `xml2abc.py` by Wim Vree (standard converter, also used by
  EasyABC). (not fetched; assumed to work as usual.)
- **Handwriting:** all the above are trained on printed music. tonos.pdf is handwritten:
  expect OMR to fail there (assumed, not measured).

### What we already have (ai-client)

- ai-client routes a `vision` task to Gemini, then OpenRouter
  `nvidia/nemotron-3.5-super-vl:free` (ai-client `ai_client/__init__.py:54-55`); pdf-worker
  already sends page images to it (`docs/experiments/drop-in/automarks.py:22-25`).
- Free text models: `google/gemma-4-31b-it:free` (vision-capable family, unverified on
  OpenRouter); local LM Studio `qwen/qwen3.5-9b` (README.md:91); MLX-VLM server for
  PaddleOCR-VL (README.md:194).

## Options

| Option | Expected quality | Cost | Effort | Risks |
|---|---|---|---|---|
| A. Keep Claude, make the loop a skill (crop → staff guides → ABC → render abcjs back next to the crop → compare) | High (measured: 47 semitonos + 56 himnos done, 0 tab conflicts) | Claude usage | Small: tools exist in scratch/ | Not free |
| B. Audiveris → MusicXML → xml2abc, then fix in the melody editor | Good on clean printed scores (~94% monophonic for SMT; Audiveris assumed similar); poor on handwriting | Free, local | Medium: Java app, CLI batch, a small converter wrapper | AGPL (fine as an external tool); chords/lyrics need cleanup |
| C. Free OpenRouter VLM (nemotron-3.5-super-vl:free) via ai-client, with the staff-guide crop | Unknown; assumed clearly below Claude | Free, 50 req/day | Small: one prompt + existing crop/guides | Rate limit; model churn; silent wrong pitches |
| D. Local VLM on the M1 (Qwen3.5-VL ~8B or similar via MLX-VLM/LM Studio) | Assumed below C | Free, private | Medium | 16 GB RAM limit, slow; likely weakest |

Hybrid worth testing: **B or C drafts, an abcjs render beside the source crop for review**:
the human fixes instead of typing from scratch.

## Recommendation

Measure before switching. Run B and C (and D if quick) on songs whose ABC we already
trust. Expectation: B is good enough for printed scores (himnos.pdf, typeset hymnals) and
cheaper than Claude; nothing free will match Claude on the handwritten tonos staffs, so
keep A for those. In any case, move `crop_pdf.py`, `staff_guides.py` and a "render ABC
beside the crop" view out of scratch/ into a tool, since they are what make any model
better.

## Open questions

- Is the existing `melody:` ABC a fair reference? It is Claude's own output, user-reviewed
  and tab-checked for semitonos; himnos less so. Hand-check the sample's references first.
- Does `gemma-4-31b-it:free` accept images on OpenRouter today?
- Does Audiveris handle the himnos.pdf staffs (small, with chord letters above)?

## Result (2026-11-30)

Option C measured in `docs/experiments/sheet-music-to-abc/`: three free OpenRouter vision models
got 7–16% of pitches right on 12 handwritten staffs, with pitch guides; gemma-4-31b was
rate-limited and not measured. Free OpenRouter models are ruled out for now; keep option A.

## Proposed experiment

- **Compare:** B (Audiveris 5.x CLI → MusicXML → xml2abc), C (nemotron-3.5-super-vl:free,
  staff crop with pitch guides, prompt asks for ABC body only with K: and M:), D optional
  (local Qwen VL via MLX-VLM). Same crops for all.
- **Data:** 20 songs from cancionero-liturgia: 10 printed (himnos.pdf), 10 handwritten
  semitonos (tonos.pdf pp. 54–55). Reference = their current `melody:`, hand-checked.
- **Scoring:** parse candidate and reference ABC to (pitch, duration) sequences (music21 or a
  small ABC tokenizer); pitch accuracy = 1 − normalized edit distance on MIDI pitches;
  duration accuracy the same on durations; key signature right (y/n); abcjs parses with
  0 warnings. Report per option × printed/handwritten, and minutes to fix one song.
- **Cost:** free; ~40 OpenRouter requests (one day's quota); Audiveris install ~0.5 h;
  about 2–3 h total.
