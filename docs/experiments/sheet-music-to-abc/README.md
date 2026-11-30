# Experiment: free OpenRouter vision models, staff image to ABC (2026-11-30)

Follows `docs/research/sheet-music-to-abc.md`. Script: `run.py` (`run`, `score`, `selftest`), run with
pdf-worker's venv (it has ai_client). Answers saved in `scratch/omr/answers/<model>/`.

**Setup.** 12 handwritten staffs of cancionero-liturgia: 6 semitonos (tonos.pdf p. 54, crops
`scratch/liturgia/b1/s01..s11`) and 6 himnos (himnos.pdf pp. 3–10; these staffs are hand-drawn
too, not printed). Each crop got the pitch guides of `scratch/staff_guides.py` (labelled A3–G5
on every line and space), the same help the Claude transcriptions had. One request per song and
model, pinned to the model (no fallbacks), `max_tokens` 2000. Prompt: key from the key
signature, notes with L:1/4, octaves C4 = `C`, bars, only the ABC.
Reference: each song's current `melody:` (Claude's transcription; semitonos tab-checked).
Scores: pitch and duration = 1 − normalized edit distance of the note sequences (key signature
applied); exact pitches = whole sequence right; key = same number of sharps/flats.
Success bar set by the user: 99%.

**Results**

| model | answered | pitch | duration | exact pitches | key right | ABC parses |
|---|---|---|---|---|---|---|
| nvidia/nemotron-3.5-super-vl:free | 12/12 | 7% | 6% | 0/12 | 0/12 | 11/12 |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free | 10/12 | 9% | 4% | 0/10 | 2/10 | 9/10 |
| particle-ai/particle-1:free | 7/12 | 16% | 16% | 0/7 | 1/7 | 7/7 |
| google/gemma-4-31b-it:free | 0/12 | – | – | – | – | – |

- Semitonos and himnos scored alike (within a few points) for every model.
- The answers are not near-misses: they are invented melodies (a C-major scale, `X:`/`M:` headers,
  `K:C` for a one-flat or two-sharp staff). Checked by hand on 3 answers; the scorer is right.
- nemotron-3.5-super-vl once ran to 131k tokens without answering (hence the 2000-token cap).
- gemma-4-31b-it: every call 429 "temporarily rate-limited upstream"; not measured.
- Missing answers elsewhere: empty or cut-short replies and 429s. Cost: $0, 37 requests (+11 earlier).

**Conclusion.** None of today's free OpenRouter vision models can read these staffs, even with
pitch guides: 7–16% of pitches against a 99% bar. Not worth prompt tuning: they ignore the key
signature and write melodies that aren't on the page. Keep transcribing with Claude (option A
of the research report); revisit when a stronger free vision model appears, by adding it to
`MODELS` and running `run.py run` then `run.py score` (saved answers are skipped).

## Follow-up: two printed lead sheets (2026-11-30)

`printed.py run|score`: whole printed pages, no pitch guides, prompt for printed lead sheets,
`max_tokens=4000`. Pages: *Veni Veni Emmanuel* (typeset PDF, D major, 19 bars, 59 notes) and
*Bendigamos a Cristo* (scanned typeset page, C major, ~31 bars, 116 notes). Reference: Claude's
transcription (`scratch/omr/printed/ref_*.abc`; Bendigamos bar 30 and the repeat are uncertain).

| model | song | notes ref/got | pitch | duration | key right |
|---|---|---|---|---|---|
| nemotron-3.5-super-vl | veni_veni | 59/64 | 3% | 78%* | no |
| nemotron-3.5-super-vl | bendigamos | – (cut off at 4000 tokens) | – | – | – |
| nemotron-3-nano-omni | veni_veni | 59/56 | 20% | 85%* | yes |
| nemotron-3-nano-omni | bendigamos | 116/126 | 27% | 13% | yes |
| particle-1 | veni_veni | 59/77 | 27% | 62% | yes |
| particle-1 | bendigamos | 116/160 | 29% | 21% | yes |
| gemma-4-31b-it, gemma-4-26b-a4b-it | both | 429 upstream | – | – | – |

\* Meaningless: both nemotron answers are the **chord names** (`Bm Em A D ...`), not notes; the
scorer reads chord letters as notes and Veni Veni is nearly all quarter notes.

- Printed and clean did not help: chord names copied as melody, or invented tunes (particle-1
  repeats one made-up 11-bar phrase five times). Key signature read right when there was one.
- Cost: $0, 10 requests. Conclusion unchanged: free OpenRouter models can't read sheet music.
