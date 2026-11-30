# Research: sheet music images to editable staff notation

Date: 2026-11-30. Follows `sheet-music-to-abc.md` and `docs/experiments/sheet-music-to-abc/`.

## Goal and criteria

- **Objective:** from a photo or PDF of a staff, get notation the user can play, correct and
  reuse: the book's `melody:` ABC, and also a file a notation editor opens (MusicXML).
- **Success:** >= 99% of pitches and durations right after at most a few minutes of fixing per
  song (the bar set for the last experiment); the result opens in the melody editor and in
  MuseScore with lyrics/ties intact.
- **Constraints:** free or cheap; Apple M1 16 GB; most of our staffs are **handwritten**
  (tonos.pdf, and the himnos staffs too, as the last experiment found).
- **Questions:** which tool reads the image best (printed vs handwritten)? Which format and
  editor to edit in? How to move between ABC and MusicXML?

## Findings

### What we have (repo)

- Storage: `melody:` ABC body plus `tab:` per song (`builder/songs.py:38-39, 203-222`; tab
  count checked at `:159-171`). Drawn with abcjs 6.4.4 (`builder/render.py:246-251`,
  `web/js/melody.js:15-46`, playback `:166-204`).
- Editing already exists: `web/editor/melody-editor.js`, draggable notes on an abcjs staff
  with the ABC textarea kept in sync, add/delete/length buttons, suggested tab, Play
  (`:91-175`); saved by `importer/editor.py`. No import/export: no MusicXML, MIDI or OMR code.
- Image to ABC so far: Claude by eye with crops (`scratch/crop_pdf.py`), pitch guides
  (`scratch/staff_guides.py`) and a tab check (`scratch/liturgia/check_all.py`); 100+ songs done,
  user-reviewed (see `sheet-music-to-abc.md`).
- **Measured:** free OpenRouter vision models scored 7-16% pitches on 12 handwritten staffs
  (`docs/experiments/sheet-music-to-abc/README.md`). Rejected; nothing has changed since.

### Reading the image (web)

- **Audiveris 5.11** (Jul 2026, AGPL, free): local, macOS arm64 DMG (unsigned), CLI batch,
  MusicXML out. The mature open-source OMR; MuseScore's "Import PDF" is Audiveris on their
  servers. No accuracy numbers; users report uneven results, lyrics missed on poor scans.
  https://github.com/Audiveris/audiveris/releases, https://musescore.org/en/node/301061
- **homr / oemer** (open source, pip, photo to MusicXML): pitch and rhythm only, README says
  "some errors"; no measured accuracy. https://github.com/liebharc/homr
- **LEGATO** (ICLR 2026): end-to-end, ABC output, best measured on typeset scores (47-68% less
  error than baselines); lyrics out of scope, research code only. https://arxiv.org/abs/2506.19065
- **Apps:** PlayScore 2 (Mac M1+/iPad, free tier, Pro ~$60/yr; claims lyrics and chord
  symbols), Soundslice (2 pages/month free, ~$5/mo for 100), ScanScore, SmartScore. All
  printed-only; ScanScore and Opuscan say no handwriting. No head-to-head numbers published
  (one qualitative review: https://www.scoringnotes.com/reviews/a-review-of-optical-music-recognition-software/).
- **Handwriting:** no usable 2025-2026 model or app found; only datasets (CVC-MUSCIMA,
  MUSCIMA++, MusiCorpus 2026). PhotoScore has a handwritten mode, unmeasured.
- **General VLMs:** weak at notation in every benchmark found: NOTA best baseline (Gemini)
  33% on music-info extraction (https://arxiv.org/html/2502.14893v1); MusiXQA: GPT-4o
  "struggles". No published numbers for Claude/GPT-5/Gemini 3. Our own result agrees for free
  models; Claude's quality here came from the agent loop (guides, tab check, review), not the
  model alone.

### Editing and formats (web)

- **MusicXML** is the exchange format every editor reads; **ABC** is what abcjs and our editor use.
- ABC to MusicXML: `abc2xml.py` (Wim Vree; also inside EasyABC) or music21 (reads ABC, writes
  MusicXML, does not write ABC). MusicXML to ABC: `xml2abc.py` (Vree). Round-trip loss of
  lyrics/chords/ties: not verified.
- **MuseScore 4** (free, macOS): full editor, opens MusicXML; ABC only via a flaky plugin, so
  convert first. Flat.io / Noteflight free tiers limit scores and exports. Verovio renders,
  doesn't edit. https://musescore.org/project/abc-import

## Options

| Option | Quality | Cost | Effort | Risks |
|---|---|---|---|---|
| A. Claude loop (crop, guides, tab check) → ABC → our melody editor; `abc2xml` when a MusicXML file is wanted | High, measured on 100+ handwritten songs | Claude usage | Small: make the scratch tools a skill/tool, add an "export MusicXML" step | Not free; review still needed |
| B. Audiveris (local) → MusicXML → MuseScore to fix → `xml2abc` into `melody:` | Good on clean printed (assumed, no numbers); fails on handwriting (assumed) | Free | Medium: install, CLI wrapper, converter | Lyrics/chords lost; AGPL fine as external tool |
| C. PlayScore 2 or Soundslice → MusicXML → as B | Printed only; vendor claims lyrics+chords | ~$5-60/yr | Small: manual app use | No batch; unmeasured |
| D. Hybrid: B/C draft, then Claude checks the draft against the crop and the tab | Assumed best for printed at lower Claude cost | Some Claude usage | Medium | Draft errors may anchor the review |

Rejected: free OpenRouter VLMs (measured 7-16%), local VLMs (assumed weaker still).

## Recommendation

- **Handwritten (most of our material): keep A.** Nothing free or commercial reads
  handwriting; Claude with the loop is the only measured success. Move `crop_pdf.py`,
  `staff_guides.py` and the tab check out of scratch into one tool/skill.
- **Editing: keep ABC as the source and the melody editor for small fixes; add a MusicXML
  export (`abc2xml`) so a song opens in MuseScore for bigger work**, and an `xml2abc` import
  for files that come back. That gives "use and modify" without new editor code.
- **Printed scores (when they come): Audiveris first** (free, local, batch), PlayScore 2 as the
  cheap fallback; measure before relying on it.

## Open questions

- Do we have printed scores to transcribe at all? The himnos staffs proved handwritten.
- Does `abc2xml`/`xml2abc` keep our lyrics (`w:`), chords and ties on a round trip?
- Is Audiveris any use on our neat handwritten staffs (cheap to check once installed)?

## Proposed experiment

- **Compare:** (1) round trip of current `melody:` ABC → `abc2xml` → MusicXML (open in
  MuseScore) → `xml2abc` → ABC; (2) Audiveris 5.11 CLI on the 12 staff crops of the last
  experiment plus ~6 printed staffs (any public-domain typeset hymn); MusicXML → `xml2abc`.
- **Data:** the 12 songs of `docs/experiments/sheet-music-to-abc/` (reference = their
  `melody:`); 6 printed staffs with a hand-made reference.
- **Scoring:** reuse `run.py score` (pitch and duration edit-distance accuracy, key right);
  round trip: notes, ties, lyrics, chords identical (y/n per song); minutes to fix one song in
  MuseScore.
- **Cost:** free, no API calls; Audiveris install ~0.5 h; ~2 h total.
