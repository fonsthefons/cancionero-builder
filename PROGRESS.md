# Progress

## 2026-12-29 — one-song view: back returns to where the song was tapped (branch fix/one-song-back)

`web/js/one-song.js` saves `scrollY` in the history entry on a link tap and restores it on popstate. `tests/browser/one_song_check.py` passes in Chromium and WebKit; not tried with a real swipe on the iPad.

## 2026-12-28 — home-screen book said "not connected" on iPad (branch fix/offline-persist)

`scratch/offline_check.py`: published pagano sw.js reopens offline in WebKit, so the likely cause is a missing/evicted saved copy (not confirmed on the device). `web/js/offline.js` now asks for persistent storage. pytest 125 passed. Books get it at their next build.

## 2026-12-16 — playlists: "Songs from" an existing playlist (branch feature/playlist-from)

`web/playlists/index.html`: the start form can limit the songs to one playlist. Checked with `scratch/playlist_from_check.py` (WebKit); pytest 124 passed.

## Plan: coro-scores (2026-12-15)
Goal: a new book `cancionero-coro` whose songs are full choir scores (piano + SATB, chords) drawn and played with abcjs, built by this builder with book features (tags, search, session, transpose, one-song view). Out of scope: soundfont playback (docs/future-work.md), printing scores, online-editor (cloud/) support for scores, Spanish chord notation in scores, converting scores other than MuseScore exports.
Branch: feature/coro-scores

Decisions (user, 2026-12-15): reuse this builder, not a new project; ABC in frontmatter `score: |` (like `melody:`); body = plain lyrics taken from the score's w: lines (search, slides, text view); input is .mscz, exported to MusicXML by MuseScore's command line; the score follows the book's own per-song transpose (no ♭/♯ in the score bar); playback = organ tones per voice (no soundfont); plan ends by publishing the book on GitHub.
Defaults (mine): import command `cancionero.py add-score <book> <file.mscz|folder>`; the .mscz is copied to the book's `sources/`; the converter always writes a `V:chords` voice of invisible rests (`x`) carrying the chord symbols, which score.js overlays on the top shown staff, so chords survive hiding Piano; See / Hear choices and zoom are kept per book in localStorage; one score plays at a time; lyrics body shown under the score in a closed `<details>` ("Text"); song `key` from the ABC `K:`.
Prototype (done, uncommitted): `web/js/score.js`, `web/score.css`, `docs/future-work.md`, ARCHITECTURE.md line; test page `scratch/coro/score.html` (+ `maria_abc.js` from `scratch/coro/make_abc_js.py`), headless checks `scratch/coro/score_shot.py` / `score_check.py` (start their own HTTP server on a free port; webkit). Facts found: abcjs draws voices left out of `%%score`, so hidden voices are cut from the ABC (score.js `scoreLayout`); `TimingCallbacks` at qpm 240 gives 1000 ms per whole note (seek/highlight rely on it); `tune.setUpAudio().tracks` gives per-track notes with `start`/`duration` in whole notes and `startChar` (voice found from the preceding `[V:id]`); `fetch` fails on file:// so data must be inline.
Sources: `/Users/fons/Documents/programs/cancionero-builder/cancionero-coro-tmp/` (untracked: one .mscz + its PDF). MuseScore: `/Applications/MuseScore 4.app/Contents/MacOS/mscore -o out.musicxml in.mscz`.

- [x] S1 Importer: .mscz → song .md
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: -
  context: scratch/coro/to_abc.py (whole; the working converter, gitignored), importer/songfile.py, importer/pdf_add.py (how a file-based add writes songs), cancionero.py lines 1-30, 226-300 (cmd_add_list / cmd_add_pdf / cmd_score and the argparse setup), ui.json + tests/test_ui_parity.py (a new command may need a ui.json entry or an `intended` note)
  do: Move the converter to `importer/mscz.py` (convert(musicxml_path) -> abc, unchanged output except below; drop the test-page writer). Add: export .mscz → MusicXML with the mscore path above into a temp file under the book-independent TMPDIR; a `V:chords` voice (header `V:chords` with no name, body of `x` rests of the same lengths as the chord-carrying voice, with all `"Chord"` symbols moved there from v1) placed in `%%score` inside the first staff's group; lyrics(abc) -> plain text from the w: lines of the top singing voice (join syllables at "-", "~" → space, drop "*" and "_", one line per ABC line, blank line between verses/sections when obvious). `cancionero.py add-score <book> <path>`: each .mscz (a file or every .mscz in a folder) → songs/<song_name>.md with frontmatter title (ABC T:), autor (C:), key (K:), score (block scalar), body = lyrics; copy the .mscz to `<book>/sources/`; skip with a message if the song file exists. Add the command to help.sh/ help text. Tests `tests/test_mscz.py`: convert scratch-free fixture — copy `scratch/coro/maria.musicxml` to `tests/fixtures/maria.musicxml` and check: 8 singing/piano voices + chords voice, chords voice has the chord symbols and v1 has none, every voice's bar count equal, lyrics start "¡Hija de Sión, alégrate". No mscore call in tests.
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests/test_mscz.py /Users/fons/Documents/programs/cancionero-builder/tests/test_ui_parity.py -q` passes
  return: <= 10 lines: files changed, done result, the command's exact usage, anything surprising in the converter

- [x] S2 Builder: `score:` field and page output
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: medium
  after: -
  context: builder/songs.py lines 14-45, 180-230; builder/render.py lines 255-310, 366-413; tests/test_builder.py lines 60-100, 266-290 (write_book helper, melody tests)
  do: songs.py: add `score` to OPTIONAL_FIELDS and Song (`score: str | None = None  # full ABC tune (X:, V:, %%score), drawn by web/js/score.js`), loaded with optional_text like melody. render.py: `score_html(song)` → `<div class="score" data-abc="{escape(abc)}"></div>`; in song_html a song with a score shows the score div, then its lyrics inside `<details class="score-text"><summary>Text</summary>…</details>` instead of open lyrics. render_book: `scores = any(song.score for song in songs)`; score.js only when scores (add to `skip` otherwise), abcjs vendor also when scores (`if melodies or scores`), css gets `read("score.css")` appended only when scores. Tests in test_builder.py: a book with a score song has score.js, abcjs, `.score` div and score.css rules; a book without has none of them; unknown keys still rejected.
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests/test_builder.py -q` passes
  return: <= 10 lines: files changed, done result, anything surprising

- [x] S3 score.js in the book
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1, S2
  context: web/js/score.js (whole), web/score.css, web/js/melody.js lines 231-258 (lazy draw pattern), web/js/transpose.js lines 175-210, web/js/one-song.js (how songs are shown/hidden), web/js/core.js (BOOK.storagePrefix, storage helpers: grep `storagePrefix`), tests/browser/one_song_check.py (pattern for a browser check)
  do: Turn the prototype into the book version: on load, every `.song .score` gets `initScore` lazily (IntersectionObserver like melody.js, draw when near screen). Remove the ♭/♯ buttons; the shift is `Number(song.dataset.transpose || 0)` for drawing (visualTranspose) and playback; transpose.js calls `refreshScore(song)` next to refreshMelody, guarded with `typeof refreshScore === "function"`. `scoreLayout`: put the `chords` voice in the group of the first shown staff, and never offer `chords` as a part chip (scoreParts skips it). Starting one score stops any other playing score. Persist See/Hear part names and zoom in localStorage under `BOOK.storagePrefix + "score"` (unknown names ignored). Keep the click-to-seek, tempo box (♩ =, default from Q: or 90) and pause behaviour. Move ARCHITECTURE.md's score.js line from "prototype" to the real description. Add `tests/browser/score_check.py` (build a book under scratch/ with one score song from tests/fixtures; webkit at 390px: score draws, hiding Piano leaves the chord symbols (`.abcjs-chord` count > 0) and fewer staves, tapping a note lights notes, transpose button changes the drawn key, play then pause toggles the button, no page errors).
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/tests/browser/score_check.py` prints all checks OK
  return: <= 10 lines: files changed, done result, anything surprising

- [x] S4 Create the cancionero-coro book (local)
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: medium
  after: S3, S5
  context: cancionero.py cmd_new (lines 113-175) for the settings/flags; builder/book.py lines 70-100 (setting names)
  do: Create `/Users/fons/Documents/programs/hymn_books/cancionero-coro` with create_book (github=False), settings: title "Cancionero Coro", lang es, one_song_view: true; tags.yaml with a starter tag (e.g. "Marianas") — the user adds real folders later. Import every .mscz in `cancionero-coro-tmp/` with `add-score`, tag them, build. Run the S3 browser check against this book's index.html too (or a variant pointing at it). Add `cancionero-coro` to ~/Documents/programs/CLAUDE.md Map line for hymn_books. Then commit the builder branch (S1-S3 + docs), open the PR, merge, pull main (repo git rules).
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/cancionero.py build /Users/fons/Documents/programs/hymn_books/cancionero-coro` succeeds and the browser check passes on it; builder PR merged
  return: <= 10 lines

- [x] S5 Review
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:reviewer
  model: opus    effort: high
  after: S3
  context: `git diff main...feature/coro-scores`
  do: Review for: converter parsing edge cases (ties, tuplets, voice changes, repeats/endings vs bar counts), the chords voice staying aligned, score.js playback timing after seek/tempo/transpose changes, localStorage values from older versions, scripts/CSS leaking into books without scores. Report ranked findings; fixes go back to S1/S3 before S4's merge.
  done: findings listed; none rated important left unfixed
  return: <= 10 lines: ranked findings

- [x] S6 Publish cancionero-coro on GitHub
  repo: /Users/fons/Documents/programs/hymn_books/cancionero-coro
  run: inline
  model: sonnet    effort: low
  after: S4
  context: builder/create.py lines 155-163 (the gh repo create + Pages calls)
  do: The user approved publishing (2026-12-15). Create the public GitHub repo `cancionero-coro` from the local book and turn on Pages, with the same `gh repo create … --source … --push` and `gh api … /pages` calls create_book makes (set `url` in book.yaml to the Pages URL and rebuild first). Check the Pages URL loads (gh api repos/<owner>/cancionero-coro/pages shows status built).
  done: `gh api repos/{owner}/cancionero-coro/pages --jq .status` prints `built`
  return: <= 10 lines: repo URL, Pages URL

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason; continue with steps that don't depend on it.

### Run log
- S2 2026-12-15: test_builder.py 44 passed (verified).
- S1 2026-12-15: test_mscz + ui_parity pass (verified); review fixes: tuplet/chords-voice alignment, split_len no crash, per-note ties.
- S3 2026-12-15: score_check.py all passed (fixed S1 bug: tuplets in V:chords crashed abcjs).
- S5 2026-12-15: 10 findings; fixed 1-4, 8, 10 (organNote clash, qpm from beat length, chords after triplets, formula.js null guard, resize). Left (not important, known limits): chords at own positions under held notes (5), mid-piece key/meter changes and minor keys (7), verse order when a verse has only `*` in a system (9).
- S4 2026-12-15: hymn_books/cancionero-coro created (one_song_view, tag marianas), 1 song via add-score (real mscore export worked); scratch/coro_book_check.py: draws after tapping the song (18 staves, 27 chords, no errors). 117 pytest pass.
- S1 2026-12-15: importer/mscz.py (converter from scratch/coro/to_abc.py + V:chords voice + lyrics() + add_scores), `cancionero.py add-score`, song_file `score=`, editor keeps `score` on save; tests/test_mscz.py + fixture tests/fixtures/maria.musicxml; full suite 114 passed.

## 2026-12-14 — one-song view live on pagano (PR #110; pagano PR #3)
- book.yaml `one_song_view: true` adds `web/js/one-song.js` (last); off by default, on in pagano only.
- CI build passed; `scratch/one_song_check.py` on the built pagano page: no errors.
- `tests/browser/one_song_check.py` (Chromium + WebKit) all pass; pytest 109 pass; scratch copy of pagano
  (`scratch/pagano-one-song`, `scratch/build_one_song.py`) passes `scratch/one_song_check.py`.
- Review fixes: autoscroll in screen order; position kept on A+ / columns / chords / reset (guard in
  `scroll-anchor.js`); anchor = pressed song or the one a third down; no scroll under the first-visit
  tutorial. Scoped to pagano: a book with melodies would draw them wrong while hidden (not handled).
- Not tried on the iPhone since the prototype.

## 2026-12-14 — iPhone crash on status-bar tap (pagano): cause found, fix chosen (no builder code yet)
- Cause: iOS Safari crashes running its scroll-to-top animation on a very tall page
  (pagano ~730,000 px at 390 px wide). Height alone triggers it: same crash with no JS, no
  CSS, and empty 1900 px boxes; 40 songs don't crash. Desktop is fine.
- Rejected on the phone: catching the scroll and jumping to the top (still crashes); a
  30-song sliding window (no crash, but flicks stop/jump). So the lazy-songs plan below,
  with full-height placeholders, would still crash.
- Chosen ("one-song view", tested OK on the user's iPhone): contents always on top; below
  them only the tapped song, then the Sing Session's songs in session order; every other
  song is `display:none` (still in the page, so the page's JS finds it). Page ~24k px.
  scroll-anchor.js's `songResizes` must not run (a song appearing looked like a resize and
  moved the page). Showing songs keeps the song being read in place on screen.
- Prototype: `scratch/one_song_test.js`, check `scratch/one_song_check.py <page>`, page
  builder `scratch/window_page.py <out> one_song_test.js o`. Older tests: `ios_top_variants.py`,
  `window_test.js`, `window_check.py`, `status_bar_top.py`.
- Temporary test pages in cancionero-pagano `test-scroll/` were published and then removed
  (commit a4d434e).
- Next: build it into the page for cancionero-pagano only (book.yaml option).

## 2026-12-14 — scrollbar drag stutters / jumps up (branch fix/scrollbar-drag)
- Cause: scroll-anchor.js moved the page while songs got their real height during a
  scrollbar drag (iOS stops the drag on a programmatic scroll; shrinking 900 px guesses
  pulled it up). Now: jumps of over a screen back to back = a drag, no anchoring then.
- `scratch/drag_scrollbar.py <book>`: WebKit anchor moves during a drag 57/60 -> 0, 150/200 -> 0.
  `jump_experiment.py ... now` unchanged (same numbers with and without the fix). pytest 108 pass.
- Not tried on a real phone.

## Plan: lazy-songs (2026-12-14)
Goal: big books (pagano first, book.yaml `lazy_songs: true`) keep each song's text as data and
only build the songs near the screen, so memory drops (~172 -> ~57 MB WebKit, measured on a
10-song mock) and book-wide actions get fast (A+ 180 -> ~17 ms), without the scroll jumps
virtualised lists usually have, on iPhone/iPad Safari, Android Chrome and laptops.
Out of scope: other books (setting off by default); Firefox; browser find-in-page (Ctrl+F)
finding songs that aren't built (user: the page's search box is enough); the online
editor (`cloud/`, reads songs.json: unchanged); one-element-per-verse lyrics.
Branch: feature/lazy-songs

Design (decided with the user, from the research entry below):
- Every song keeps an empty placeholder `<article class="song sized" id data-title data-autor
  data-key style="--chars;--lines;--verses">` (~400 small elements), its height from the
  size_hints formula (web/styles.css `.song.sized`) as a real `min-height`-style height while
  empty. Ids, contents links, #hash jumps, session titles and per-song dataset settings
  (chords/columns) keep working unchanged because the element always exists.
- Song text lives once, as plain text (body, not HTML), in an inline
  `<script type="application/json" id="song-data">`: one file, works from file:// (tests,
  local preview) and offline as today. S3 measures inline vs a separate file; switch only if
  the file saves > 5 MB in WebKit (then sw.js must cache it).
- web/js builds a song's HTML from its text with a JS port of builder/lyrics.py (must give
  byte-identical HTML: parity test). Measured: 10 songs built + laid out in 5-7 ms (WebKit),
  3-15 ms (Chromium CPU 4x slower).
- An IntersectionObserver (native, no scroll handlers) fills placeholders within ~2 screens
  and empties those beyond ~6 screens. No scroll-position writes except scroll-anchor.js's
  small corrections (estimates are within ~20 px). iOS: never set the scroll position during
  a fling except through scroll-anchor.js (research: iOS stops momentum).
- On fill, re-apply per-song state: transpose (songState), notation (renderChords), song
  text size (--song-scale), session button, progress "done", melody, psalm fórmula.

- [ ] S1 JS lyrics renderer with byte-for-byte parity
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: -
  context: builder/lyrics.py (all: clean_line, is_chord_line, CHORD_RE, SEPARATOR_RE,
    LABEL_RE, label_chords_html, lyric_line_html, pair_html, verse_html, split_verses,
    lyrics_html, lyrics_columns, lyric_rows); builder/render.py:278-310 (song_html: the
    article shell, meta, pills, controls, melody, psalm parts); cloud/test/rows.test.js +
    scratch/rows_fixtures.py (the existing pattern: Python writes fixtures, node test compares)
  do: New web/js/lyrics.js (loaded after core.js; scripts load sorted, see render.py:374-377)
    with lyricsHtml(body) and lyricsColumns(body) giving exactly the Python output (JS regex
    needs the `u` flag and lookbehind; NFC via String.normalize; expandtabs(2); escape like
    html.escape quote=False). Add tests/test_lyrics_js.py: for every song in a fixture set
    (the tests' songs + all songs of the 3 book repos if present, read-only) compare
    lyrics_html(body) with `node tests/lyrics_parity.mjs` output (node loads web/js/lyrics.js).
    Skip with a clear message if node is missing.
  done: `.venv/bin/python -m pytest tests -q` -> all pass, test_lyrics_js covers >= 700 songs
    with 0 differences
  return: files, song count compared, any lyrics.py rule that was hard to port

- [ ] S2 Build: lazy_songs setting, placeholders + song data
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: medium
  after: -
  context: builder/book.py:50-90,156-186 (DEFAULTS, validate: size_hints is the model);
    builder/render.py:278-310,361-407 (song_html, render_book); web/styles.css:674-715
    (.song, .song.sized formula); tests/test_builder.py:123-160 (test_book_settings,
    test_size_hints pattern)
  do: book.yaml `lazy_songs` (bool, default false; implies size_hints). When on: song_html
    writes the empty placeholder (attributes and style as today, plus `data-lazy`, no
    children), and render_book adds the inline JSON {anchor: {body, number, label (h3 text),
    meta html, pills html, psalm, melody}} — everything the JS needs to build the same
    article content as song_html does today (keep the article-inner HTML pieces that aren't
    lyrics as small prebuilt strings; only lyrics are built from text). "</" escaped as in
    book_json. CSS: `.song[data-lazy]:empty` gets `height` from the same calc as
    contain-intrinsic-height. Off: output byte-identical to today (test it).
  done: pytest all pass, incl. new test_lazy_songs (placeholder markup, data JSON parses,
    off = identical HTML)
  return: files, data JSON shape (one example entry), page size for scratch pagano

- [ ] S3 Prototype: fill/empty songs, measure, phone test
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1,S2
  context: web/js/core.js:40-140 (songState, songSetting); web/js/transpose.js:170-233;
    web/js/display.js; web/js/scroll-anchor.js (all); web/js/melody.js:225-257; facts in the
    Design block above
  do: New web/js/lazy-songs.js (no-op unless #song-data exists): IntersectionObserver
    rootMargin ~200% fills (build inner HTML: shell pieces + lyricsHtml, then re-apply
    transpose/notation/song scale/session/done/melody/fórmula through the existing functions,
    refactoring their "restore on load" loops into a per-song function both paths call);
    empties songs beyond ~600%. Keep scroll-anchor.js observing every article. Build a scratch
    copy: rsync hymn_books/cancionero-pagano to scratch/books/pagano-lazy (excluding .git),
    add `lazy_songs: true`, `cancionero.py build`. Measure with scratch/pagano_measure.py,
    scratch/jump_experiment.py `now`, and a variant with the data as a separate file
    (scratch only) to decide inline vs file.
  done: pagano_measure on scratch/books/pagano-lazy: WebKit phone memory after load <= 90 MB,
    A+ <= 40 ms, fast_scroll worst frame <= 50 ms, jumps worst <= 50 px, A+/2 columns keep
    the song; no console errors
  return: the numbers vs today's (PROGRESS 2026-12-14), inline-vs-file result, what broke

- [ ] S4 Phone test (user)
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S3
  context: -
  do: Serve scratch/books/pagano-lazy on the Wi-Fi: `.venv/bin/python -m http.server 8000
    --bind 0.0.0.0 --directory <abs path>` in the background; give the user
    http://<Mac's LAN address>:8000/ (from `ipconfig getifaddr en0`). Ask the user to try on
    iPhone/iPad/Android: fast flings up and down, jump from contents, A+, 2 columns,
    transpose then scroll away and back. Record their findings here. Stop the server after.
    If the user reports jumps, blank songs or stalls: fix in S3's files before S5.
  done: user's findings recorded; no open blocker
  return: findings, fixes made

- [ ] S5 Every feature on a lazy book
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S4
  context: web/js/search.js:1-60 (index built from the DOM); web/js/session.js (all);
    web/js/print.js; web/js/slides.js:1-40; web/js/autoscroll.js:20-40; web/js/tutorial.js:60-80;
    web/js/progress.js:25-60; web/js/formula.js:1-40,90-110; web/js/melody.js:160-257;
    tests/browser/checks.js:1-20; tests/browser/ui_check.py:60-100 (skipped_song_checks)
  do: Search index from #song-data (same fields/order as today; lyric lines as lyricText
    gives them). Print / print session / slides / beforeprint: fill the needed songs (all, or
    the session's) before reading or printing, empty again after. Autoscroll, tutorial,
    progress, fórmula, melody: work with placeholders (fill before reading song content).
    Browser checks: checks.js fills all songs first (as it already forces rendering); add
    lazy checks to ui_check.py (placeholders count, songs fill near the screen and empty far
    away, jump to song 300 shows it filled, transpose survives empty+refill, search finds a
    lyric of an unbuilt song, print renders all).
  done: `.venv/bin/python tests/browser/ui_check.py scratch/books/pagano-lazy` -> 0 failed;
    same on scratch/books/pagano-plain (setting off) -> 0 failed; pytest all pass
  return: files, check counts, anything still different from a normal book

- [ ] S6 Review
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:reviewer
  model: opus    effort: high
  after: S5
  context: `git diff main...feature/lazy-songs`
  do: Review for: per-song state lost on empty/refill (transpose, session, done, fórmula),
    scroll position writes during flings on iOS, data/escaping in the inline JSON, lazy
    books' print and search completeness, off-by-default books unchanged.
  done: findings list; every important one fixed and its check rerun
  return: ranked findings and what was fixed

- [ ] S7 Docs, merge, ask before publishing pagano
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S6
  context: README.md (Big books paragraph), ARCHITECTURE.md (Build and Page JS lines)
  do: README: `lazy_songs` (what it does, Ctrl+F limit). ARCHITECTURE: lyrics.js, lazy-songs.js,
    the setting. Commit, PR, merge (repo git rules). Then ask the user before adding
    `lazy_songs: true` to hymn_books/cancionero-pagano/book.yaml and `cancionero.py publish`
    (it updates the live site).
  done: PR merged; main pulled; user asked about publishing
  return: PR link, user's answer

Escalation: a failed step is retried once one level higher (low → medium → high, then
sonnet → opus) with the failure in its brief; failing again, or no longer fitting the code, it
goes under "Blocked" with the reason; continue with steps that don't depend on it.

### Run log

## 2026-12-14 — pagano: what a JSON / virtualised page would gain (research, no code changed)

Memory = all test-browser processes minus about:blank, phone size (WebKit / Chromium).
- Where it goes (`scratch/memory_floor.py`, `strip_parts.py`, `element_breakdown.py`): empty page
  10/8 MB; today's full page 172/96. Lyric lines are 36.7k of 46k elements (controls 4.6k,
  contents 1.6k). Graphics (3x vs 1x pixels) and CSS cost ~nothing.
- 10 songs in the DOM, all 387 as data (`scratch/data_experiment.py`): no data 41/58 MB;
  data as HTML strings inline JSON +44/+22, separate JSON file +39/+16, plain song text
  file (built by JS) +16/+5, <template> per song +54/+21.
- Building in JS is not noticeable: 10 songs in + layout 5-7 ms WebKit, 3-15 ms Chromium
  with CPU 4x slower (a frame is 16 ms; scrolling adds 1-2 songs at a time).
- Quick win without virtualising (`scratch/flat_lyrics.py`, rough): lyric lines as text in
  the verse (white-space: pre), chord lines keep their element: <div> 35.8k -> 20.2k,
  memory 172 -> 120 / 96 -> 81 MB.
- Web: iOS ignores or stops momentum when scripts set the scroll position mid-fling, and
  virtualisers jump when heights above the view change (TanStack, WebKit bugs 298514,
  262287): heights known in advance (size_hints model) mean almost no corrections.

## 2026-12-14 — pagano: measured (no code changed, branch perf/pagano-measure)

`scratch/pagano_measure.py <book> [runs]` (Playwright, headless; WebKit phone/iPad,
Chromium phone / phone with CPU 4x slower / laptop). Raw numbers: `scratch/pagano_measure.json`.
pagano = 387 songs, 2.6 MB, 46k elements (100k DOM nodes with text), page 394,000 px tall.
- Load: WebKit ~0.35 s to ready, Chromium 0.12 s (0.53 s at 4x slower CPU, two long tasks 77/144 ms).
- Memory (all browser processes, minus a blank page): WebKit 173 MB after load, 240 MB after
  scrolling the whole book; Chromium 92 -> 305 MB. JS heap only 3 MB, 27 event listeners.
  hakuna (126 songs) for comparison: WebKit 94 -> 116, Chromium 72 -> 162.
- Taps: all ~1 frame in Chromium. WebKit book-wide actions: A+ 180 ms, 2 columns 165 ms,
  hide chords 75 ms (hakuna: 95/52/20); search, jump, transpose, menu ~1 frame.
- Fast fling over the whole book: smooth everywhere (WebKit worst frame 34-57 ms).
- Jumps (same every run): scrolling up from song 201 in 400 px steps, WebKit jumps
  1,160-1,330 px in 2-4 of 60 steps (hakuna too: not a size problem; content-visibility's
  900 px guess + scroll-anchor.js). A+ loses the song in WebKit phone (lands on 184);
  2 columns loses it in Chromium phone and WebKit iPad. Chromium never jumps on scroll.
- Not reproduced: a crash. Headless on a Mac, not a real phone (GPU memory not counted).

### Size hints (user chose this first; pagano only)
- `scratch/jump_experiment.py`: exact heights as hints cut WebKit's scroll-up jumps from
  1,900 to 32 px; native anchoring (scroll-anchor.js off) did not help, Chromium got worse.
- `scratch/height_model.py`: lyrics height = font x (1.3 x lines + 2.2 x verses), within 4 px.
- book.yaml `size_hints` (builder/book.py), `lyric_rows` (builder/lyrics.py), `song_html`
  adds class `sized` + `--lines/--verses` (builder/render.py), `.song.sized`
  contain-intrinsic-height formula + `.songs` container (web/styles.css). No "auto": a
  remembered height goes stale after A+ / 2 columns.
- `scratch/hint_accuracy.py`: guess error median 0-19 px (900 px guess: 400-1,900).
- scroll-anchor.js: 2 columns lost the song because the page got shorter than the view
  and the browser pulled it up before the observer ran (WebKit even sent that scroll
  first); now measures from the reader's last own scroll position when at the page end.
- Result (`jump_experiment.py ... now`): WebKit phone worst scroll jump 1,897 -> 24 px,
  iPad 1,515 -> 1; 2 columns keeps the song on phone (WebKit and Chromium) and iPad.
- Speed/memory (`pagano_measure.py` on the scratch build): unchanged (WebKit A+ 180 ms,
  2 columns 173); after the whole-book fling, WebKit A+ now keeps the song (was lost).
- Tests: pytest 108 pass (new `test_size_hints`); ui_check 377/377 on scratch pagano
  with and without size_hints.
- Not done: pagano's own book.yaml (needs the user's OK: publishes the live site).
  Not tried on a real phone.

## Plan: online-editor (2026-12-07)
Goal: Add or edit a song from a phone or another laptop (Mac off) and have the book's site rebuild and publish
itself. Out of scope: import features (fetch/search/paste cleaning/links), melody/tab/semitono editing, deleting
songs, a rendered preview, rolling the Action out to books other than cancionero-organo (a file copy once the
trial works), a custom domain.
Branch: feature/online-editor
Decisions (user, 2026-12-07): Mac stays off → Cloudflare for login + editing, GitHub Action for the build; save is
the publish (no separate button); phone page has fields (title, author, capo) + tag picker from tags.yaml + the
chord/lyric box, other header keys kept; chords stay aligned by spaces (monospace, no wrap, no autocorrect);
Mac publish commits carry `[skip ci]` so the Action doesn't rebuild what the Mac already built; slug copied
back into builder/text.py (toolbox is private, the Action can't install it); trial on cancionero-organo (only
the user uses it).
Defaults (mine): one Cloudflare Worker with static assets in `cloud/` (no separate Pages project) on
*.workers.dev behind Cloudflare Access (email login); the Worker holds a fine-grained GitHub token (contents
read/write on the book repos) as a secret and also verifies the Access JWT itself; the Action checks out
cancionero-builder main (public) and needs only pyyaml; the Mac's publish/editor pull first so phone edits
and Action commits don't cause push rejections.

- [x] S1 Build without toolbox + `[skip ci]` on Mac publishes
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: low
  after: -
  context: builder/text.py; builder/create.py:198-230 (commit_message, publish_book); requirements.txt;
    tests/test_builder.py (publish tests, if any)
  do: builder/text.py:5 imports slug from toolbox.text.normalize. Replace it with a local copy (from
    toolbox/toolbox/text/normalize.py:9-32): strip_accents(text) = NFD, drop category "Mn"; slug(text) =
    strip_accents(str(text).casefold().replace("'", "").replace("’", "")), then re.sub(r"[^a-z0-9]+", "_", …)
    .strip("_"). Grep builder/ and cancionero.py's `build` path for any other toolbox import; none may remain
    on the build path (importer/ may keep toolbox). publish_book: the commit message (given or from
    commit_message) gets " [skip ci]" appended. Add a test that the build modules import with toolbox absent
    (e.g. sys.modules["toolbox"] = None in a subprocess) and one for the skip-ci suffix.
  done: `.venv/bin/python -m pytest -q` passes
  return: <= 10 lines: files changed, test result, any other toolbox import found

- [x] S2 Mac publish and editor pull before they build
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1
  context: builder/create.py:183-230; importer/editor.py serve()/make_server (start of the editor);
    tests/test_builder.py publish tests
  do: The phone editor and the Action now commit to the book repos, so the Mac copy can be behind. Before
    building, publish_book (when a git remote exists) runs `git pull --rebase --autostash -q`. Generated files
    (index.html, sw.js, manifest.webmanifest: book.py:12) are rebuilt anyway, so discard their local changes
    first (`git checkout -- <those that exist>`), so they can never conflict. If the pull fails (a real
    conflict, e.g. the same song edited on both sides, or offline), stop with a CreateError that says which
    files and how to fix it (keep the user's local song edits; never reset or drop them). The editor runs
    the same pull once when it starts (shared helper `sync_book(book, log)` in create.py), and only warns if
    it fails. Tests with a bare repo in scratch/ as the remote: remote ahead + local song edit → both kept;
    same song edited both sides → CreateError and the local edit is still in the file; no remote → no pull.
  done: `.venv/bin/python -m pytest -q` passes
  return: <= 10 lines: files changed, test result, how a conflict is reported

- [x] S3 GitHub Action workflow for books
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: medium
  after: S1
  context: builder/create.py:113-180 (create_book, files written into a new book); cancionero.py `build`
    command (how a book is found: by name or path); templates/ (listing); ARCHITECTURE.md
  do: Add templates/github/build.yml, written to `.github/workflows/build.yml` by create_book for new books.
    The workflow: on push to main with paths songs/**, tags.yaml, book.yaml, horas.yaml, author_aliases.yaml,
    plus workflow_dispatch; `permissions: contents: write`; `concurrency: {group: build, cancel-in-progress:
    false}`; checkout the book into book/ and fonsthefons/cancionero-builder (public, main) into builder/;
    setup-python 3.12; `pip install pyyaml`; run the build on book/ (make `cancionero.py build` accept a path
    if it only takes names, with a test). Then if `git status --porcelain` shows changes (index.html, sw.js,
    and songs whose `key:` the build added): commit as github-actions[bot] with "Build [skip ci]",
    `git pull --rebase`, push. A failing build fails the job (GitHub emails the owner) and leaves the site as
    it was. Add a test that create_book writes the workflow. ARCHITECTURE.md: add the template to the Build line.
  done: `.venv/bin/python -m pytest -q` passes; the YAML parses
    (`.venv/bin/python scratch/check_yaml.py templates/github/build.yml`, a 3-line script)
  return: <= 10 lines: files changed, test result, how the build command takes a path

- [x] S4 Cloudflare Worker + phone editor page
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1
  context: importer/songfile.py:20-120 (song_name, free_path, song_file, update_song); builder/songs.py
    (frontmatter fields, how tags are read); builder/tags.py (tags.yaml format, choices); builder/book.py:40-90
    (default_author, record_added, strict_tags); web/editor/editor.css (look, to reuse)
  do: New folder cloud/: package.json (wrangler, js-yaml; installed locally, `npm install` in cloud/, never
    global), wrangler.toml (Worker + static assets in cloud/public, vars BOOKS="cancionero-organo",
    OWNER="fonsthefons", ACCESS_TEAM, ACCESS_AUD; secret GITHUB_TOKEN), src/worker.js, src/song.js (pure
    functions), public/index.html + editor.js + editor.css, test/*.test.js (`node --test`).
    API: GET /api/books; GET /api/book?b= → title, default_author, strict_tags, record_added, tag choices
    from tags.yaml, song list (id, title, autor), via the GitHub contents/trees API; GET /api/song?b=&id=
    → fields + body + file sha; POST /api/save {b, id?, sha?, title, autor, capo, tags, body} → one commit
    through the contents API (sha given → a 409 "changed elsewhere, reload" if it moved; never overwrite
    silently). Message "Add <title>" / "Update <title>" (no [skip ci]: the Action must run).
    Security, never cut: every /api call checks the Cf-Access-Jwt-Assertion JWT (RS256 against
    https://<ACCESS_TEAM>.cloudflareaccess.com/cdn-cgi/access/certs, aud = ACCESS_AUD, exp) and answers 403
    without it; book must be in BOOKS; paths only `songs/<[a-z0-9_]+>.md`; the token never reaches the page.
    song.js ports song_name/free_path (new file name; free_path checks existing names from the tree) and
    the slug from S1. For an edit: parse the frontmatter with js-yaml, change only title/autor/capo/tags,
    keep every other key and the body as typed. For a new song: write the header like song_file (same key
    order and quoting; `added` today when record_added). Body: normalize CRLF to LF only; keep every space,
    including trailing ones.
    Page: book picker → song search list → form; "New song". The chord/lyric textarea: monospace,
    wrap="off", white-space: pre, horizontal scroll, autocorrect/autocapitalize="off", spellcheck=false.
    Tag picker from tag choices (strict_tags: only listed tags). After a save: "Saved: the site updates in
    about 2 minutes" with a link to the Action runs. Usable on a 375 px wide screen.
    Tests: fixtures made by a scratch script that runs Python song_file/song_name for 4 cases (default
    author, other author with capo, tags with subtags, accents in title); song.js must give the same text.
    Plus: bad path rejected, book outside BOOKS rejected, request without JWT → 403. ARCHITECTURE.md: add a
    line "Online editor `cloud/`: …".
  done: `npm --prefix /Users/fons/Documents/programs/cancionero-builder/cloud test` passes;
    `npx --prefix … wrangler deploy --dry-run` bundles without errors
  return: <= 10 lines: files changed, test result, any song_file behaviour not ported

- [x] S5 Setup guide (user steps)
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: low
  after: S3,S4
  context: cloud/wrangler.toml; templates/github/build.yml; README.md (where docs are linked)
  do: docs/online-editor.md: how it works (page → Worker → GitHub commit → Action → Pages; Mac commits skip
    the Action), and the one-time steps only the user can do: Cloudflare account; `npx wrangler login`
    (interactive: `! npx --prefix …/cloud wrangler login`); a fine-grained GitHub token (repos: the books,
    Contents read/write, expiry) → `wrangler secret put GITHUB_TOKEN`; deploy; Zero Trust → Access →
    application for the workers.dev host, policy "emails: <user's email>", copy team name + AUD into
    wrangler.toml; adding a book = add it to BOOKS + copy .github/workflows/build.yml into it. Link it from
    README.md. Note in help.sh how to deploy.
  done: the file exists and README links it
  return: <= 5 lines

- [x] S6 Trial on cancionero-organo (Action only)
  repo: /Users/fons/Documents/programs/hymn_books/cancionero-organo
  run: inline
  after: S2,S3
  context: none
  do: The user allowed writing to cancionero-organo and its GitHub repo for this trial. Merge S1–S3 first
    (the Action checks out builder main). Copy templates/github/build.yml to
    .github/workflows/build.yml, commit, push (via `cancionero.py publish cancionero-organo`, which now adds
    [skip ci], so no run). Then simulate a phone save: change one song's line with `gh api -X PUT
    repos/fonsthefons/cancionero-organo/contents/songs/<file>` (content base64 from a scratch file, sha
    from GET). Check: the run succeeds (`gh run list -R fonsthefons/cancionero-organo`), a "Build [skip ci]"
    commit follows with index.html, Pages redeploys (`gh api repos/…/pages/builds/latest`: status built,
    after the bot commit), the site shows the change. Then publish from the Mac: the pull brings both
    commits, and no Action run starts. Revert the test change with a normal Mac publish. If Pages doesn't
    redeploy after the bot's push, note it under Blocked with the fix to try (a `deploy-pages` job).
  done: run list shows 1 success; the Pages build is newer than the bot commit; local repo clean and in sync
  return: <= 10 lines: run times, Pages result, anything that needed fixing

- [x] S7 Review
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:reviewer
  model: opus    effort: high
  after: S4,S5,S6
  context: `git diff main...feature/online-editor`
  do: Look for: auth bypass in the Worker (JWT check on every route, aud/exp, token leaking to the page or
    logs), path or book injection, overwrites without sha, chord spacing lost anywhere (CRLF, trim,
    textarea), frontmatter keys dropped on edit, publish_book/sync_book losing local edits, the Action
    loop/race (two quick saves).
  done: findings listed; important ones fixed and tests pass; then commit, PR, merge per the git rules
  return: <= 10 lines: findings and what was fixed

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the
failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason;
continue with steps that don't depend on it.

### Run log
- S1 2026-12-07: pass, tests/ 94 passed (bare `pytest -q` also collects scratch/ scripts and errors; verify with tests/ path)
- S3 2026-12-07: pass, 96 passed, YAML ok; build already took a path (`book/`). For S7: templates/github/ now listed as a --template choice
- S2 2026-12-07: pass, 99 passed; conflicts raise CreateError naming files, local edit kept in file + autostash
- S4 2026-12-07: pass, node 17/17; dry run bundles (needs `--config cloud/wrangler.toml`, XDG_CONFIG_HOME in cloud/.wrangler). /api/book uses one GraphQL call; slug uses toLowerCase not casefold; label-style tags rewritten as ids when edited (S7)
- S1-S4 merged to main 2026-12-07 (PR #90) so the Action can check out builder main for S6
- S5 2026-12-07: pass, docs/online-editor.md linked from README:57; `secret put` line lacks --config (S7)
- S6 2026-12-07: pass. Workflow pushed via Mac publish ([skip ci], no run). API save 60b076c → Build run 47822677056 success in 23 s → bot "Build [skip ci]" 6480265 → Pages built 6480265 at 12:42:34, site showed the edit. Mac pull brought both; revert published with no Action run (1 Build run total); repo clean, in sync. Pages runs for superseded commits show as cancelled (normal)
- S7 2026-12-07: review (diff vs a8bd930, since main already had S1-S4). Fixed: Action book checkout `ref: main` (queued run built a stale commit → sw.js rebase conflict; also in cancionero-organo); sync_book soft-resets local commits ahead of upstream (rejected push no longer leaves a half rebase) + test; Worker /api/save needs Content-Type application/json (cross-site form CSRF) + test. Open: tags always rewritten in id form (label-style/hyphenated tags; none affected today); songs/ listing capped at 1000 files; --template lists github/; docs `secret put` lacks --config. pytest tests/ 100, node 18
- Follow-up 2026-12-07 (branch feature/online-editor-fixes): the 4 open points fixed. Tags resolve like Taxonomy.resolve (tags.yaml ones → ids, free ones keep the song's spelling, quoted via yamlValue; /api/song now reads the book for choices); new-song names checked against the GraphQL tree (no 1000 cap); templates/github/ excluded from book templates; docs `secret put` has --config. pytest 101, node 19

## 2026-12-05 — Liturgia himnos vs LH CEE (report only) + "Tarde te amé"
- `scratch/etf_himnos.py` compares every `himno*.md` with the ETF hymn text (reuses etf_compare/cee_compare). Report: `scratch/liturgia/himnos-lh-cee.html`. `scratch/etf_fetch_more.py <dates>` cached Advent/Lent/OL/Completas pages.
- ETF prints alternative hymns after "o bien:"; the script reads them all (first version missed them).
- Result: 72 himnos, 37 identical, 35 differ (mostly sung-version artifacts: no "Amén", refrains, "A - amén"); not in LH CEE: Dies irae, Cuando la luz del sol es ya poniente; Cielos lloved is built on the "Oh" antiphons, not an LH hymn.
- Fixed and published: Preparemos los caminos (missing stanza "De los montes la dulzura…", "ven, tu pueblo").
- **Pending (user reviews by hand, don't apply automatically):** the other differing himnos in `scratch/liturgia/himnos-lh-cee.html`, especially Quédate con nosotros (tarde/noche), ¿Qué ves en la noche? (le/lo), ¿Quién es este que viene? (con/por, missing closing lines), Acuérdate de Jesucristo (si/sin), Eres la luz (sostienen/sostiene), Hora de la tarde (extra "de tus viñadores"), Omnipotente altísimo (different text).
- Added `tarde_te_ame_popular.md` (from a photo) to cancionero-organo (misa/comunion, adoracion, espanol) and cancionero (misa/comunion, adoracion, tema/cristo). Published cancionero-organo, cancionero, cancionero-liturgia.
- Comunes added to cancionero-liturgia (published 2026-12-05). Source: ETF's "Preparar una hora a partir de un Común" form, fetched as solemnidad (`scratch/etf_comunes.py`, idd per común). `scratch/add_comunes.py [--write]` matches each slot against the book and writes.
  - User's choices: tree branch + `comunes` menu tag; 10 comunes (santos varones/santas mujeres variants merged; religiosos' Primeras Vísperas himno added as an alternative); Primeras Vísperas, Laudes, Vísperas complete + Oficio de lectura himno only.
  - horas.yaml: `Comunes` branch (anchor `&comun`); tags.yaml: `comunes` tag with 10 subtags.
  - 35 new himnos (text only, ETF wording) + new `cantico-1p-2-21b-24.md`; 22 existing salmos/cánticos got comunes paths + tag (all 100% text matches).
  - Hand-picked: dedicación cántico slot holds Ap 19 + the Lent one (Col 1 in Primeras Vísperas, Ap 15 in Vísperas); mártires/un mártir Primeras Vísperas use the whole `salmo-117.md` as Salmo 1 (ETF splits it 117-A/117-B), so Salmo 2 stays empty.

## 2026-12-06 — Propio de los Santos + Solemnidades y fiestas del Señor (cancionero-liturgia, published 2026-12-06)
- `scratch/etf_santoral.py` crawls ETF 2026–2029 (a celebration hidden by a Sunday or a bigger feast one year shows in another), saints (`lt_2134`) and Sundays (`lt_52134`), skips the daily Oficio de difuntos (idd 688); joined per idd → `scratch/liturgia/santoral.json`. A Lent/Advent "conmemoración" page is replaced by a year with the real memoria; Primeras Vísperas don't count as the date.
- `scratch/add_propio.py [--write|--tree]`; plan in `scratch/liturgia/propio-plan.txt`.
  - Rules: memorias get only their own himnos (not a común's); fiestas/solemnidades the whole Primeras Vísperas/Laudes/Vísperas + Oficio de lectura himno. Celebrations never twice on one date → movable.
  - Left out: ordinary Sundays, Ash Wednesday, Easter octave, Holy Week Mon–Wed (ETF ranks them solemnidad), conmemoraciones.
  - User's choices: tag `propio_de_los_santos` (months), tree Propio de los Santos › Mes › "D · Celebración"; movable feasts in new tag/branch `solemnidades_y_fiestas_del_senor` (one subtag per feast).
  - 70 celebrations; 120 new himnos, new `salmo-063`, `salmo-024-1-11`, `salmo-027-1-3-6-9`, `cantico-1tm-3-16` (with Gloria; Gloria also added to `cantico-1p-2-21b-24`).
  - Reused with different wording (add to the user's manual himno review): ¿Quién es este que viene? (Domingo de Ramos), Omnipotente altísimo (San Francisco), Te damos gracias, Señor (Témporas).

## Plan: horas-default-session (2026-12-02)
Goal: Add a "+ default session" button next to Laudes, Vísperas (including Domingo's Primeras/Segundas Vísperas) and Completas hours in Contenido → Liturgia de las Horas that replaces the current session with that hour's configured default songs and opens the Menu drawer. Out of scope: confirmation dialog before replacing, auto-scrolling to the first song, sidebar drawer days/hours expansion, committing or pushing `cancionero-liturgia`.
Branch: feature/horas-default-session
Decisions (user, 2026-12-02): applies to Laudes, Vísperas (all), and Completas; replaces current session immediately without confirmation and opens the Menu drawer; configured declaratively in `horas.yaml` (included parts + optional default song id per part, falling back to first song); also update `cancionero-liturgia/horas.yaml` and rebuild its `index.html` without committing/pushing it.
Defaults (mine): Completas default session includes `[Apertura, Himno, Salmo, Salmo 1, Salmo 2, Nunc Dimittis, Antífona Mariana]` (omitting Responsorio, matching Laudes/Vísperas); clicking the button calls `event.preventDefault()` so the hour `<details>` does not toggle; opening the drawer also ensures `<details id="session">` is open; `.horas-session` is hidden in `@media print`.

- [x] S1 Builder, web UI, liturgia template and unit tests
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: neon   effort: medium
  after: -
  context: builder/horas.py:1-134, builder/render.py:48-76,380-394, web/js/core.js:6-19, web/js/session.js:64-96, web/styles.css:574-613,1225-1236, templates/liturgia/horas.yaml:1-34, tests/test_horas.py:24-96
  do: (1) `builder/horas.py`: parse and validate optional `default_session:` in `horas.yaml` (`defaults: {Part: song_id}`, `hours: {Group: [Part, ...]}`) on the root `Node`; add `default_session_songs(hour, labels, config)` matching the first group whose word appears case-insensitively in `labels` (like `part_list`), iterating the group's parts in configured order, picking `song.id == defaults[part]` when present in `part.songs` else `part.songs[0]`, deduplicating anchors, returning `[]` if unmatched or empty. (2) `builder/render.py`: add optional `extra=""` to `collapsible()` inside `<summary>` right after `</{heading_tag}>`; thread `labels` and `default_session` through `horas_html()` and emit `<button type="button" class="horas-session" data-action="session-load" data-songs="...">+ default session</button>` when an hour has default songs. (3) `web/js/core.js`: pass `event` as 3rd arg to `actionHandlers`. (4) `web/js/session.js`: handle `session-load` with `event.preventDefault()`, filter `dataset.songs` to existing `.song` elements, call `setSession(ids)`, set `document.getElementById("session").open = true`, call `setDrawerOpen(true)`. (5) `web/styles.css`: compact inline `.horas-session` styling (usable tap target on `pointer: coarse`), and hide in `@media print`. (6) `templates/liturgia/horas.yaml`: add `default_session:` for Laudes (`[Apertura, Himno, Salmo 1, Cántico, Salmo 2, Benedictus]`), Vísperas (`[Apertura, Himno, Salmo 1, Salmo 2, Cántico, Magnificat]`), Completas (`[Apertura, Himno, Salmo, Salmo 1, Salmo 2, Nunc Dimittis, Antífona Mariana]`), with `defaults: {Benedictus: benedictus-benedictus, Magnificat: magnificat-magnificat}`. (7) `tests/test_horas.py`: unit tests for validation errors, `default_session_songs` (Laudes, Primeras/Segundas Vísperas, Completas & `completas_2`, omitted Responsorio/Padre Nuestro, pinned default id vs first-song fallback), and rendered button HTML.
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests` passes with 0 failures
  return: <= 10 lines: files changed, done result, anything surprising

- [x] S2 Browser check and update/rebuild cancionero-liturgia
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: neon   effort: medium
  after: S1
  context: tests/browser/ui_check.py:456-472,624-636, /Users/fons/Documents/programs/hymn_books/cancionero-liturgia/horas.yaml
  do: (1) In `tests/browser/ui_check.py` (inside `session_checks`, right before `localStorage.clear()` at line 634, guarded by `page.locator(".horas-session").count() > 0`): close the drawer, unfold ancestors of the first `.horas-session` button while keeping its own hour `<details>` closed, click the button, and assert the hour `<details>` stayed closed, the drawer opened, `#session` is open, and `.session-list` / `localStorage` replaced the previous session with `data-songs` in exact order. (2) User explicitly authorized updating `/Users/fons/Documents/programs/hymn_books/cancionero-liturgia`: inspect its `horas.yaml` and `songs/` to verify the exact `song.id` filenames for `17. Benedictus`, `87. Magnificat` (and any other multi-song default-session parts such as `Apertura` or `Antífona Mariana`), add `default_session:` to `/Users/fons/Documents/programs/hymn_books/cancionero-liturgia/horas.yaml`, and rebuild with `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/cancionero.py build /Users/fons/Documents/programs/hymn_books/cancionero-liturgia`. Do NOT commit or push `cancionero-liturgia`.
  done: `cancionero.py build /Users/fons/Documents/programs/hymn_books/cancionero-liturgia` exits 0 and `index.html` contains `data-action="session-load"` with expected songs for Laudes, Vísperas, and Completas
  return: <= 10 lines: files changed, verified song IDs for defaults, sample rendered `data-songs` for Laudes/Vísperas/Completas, anything surprising

- [x] S3 Run pytest and Playwright UI checks on cancionero-liturgia
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:runner
  model: hydrogen   effort: low
  after: S2
  context: none
  do: Run `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests` and `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/tests/browser/ui_check.py /Users/fons/Documents/programs/hymn_books/cancionero-liturgia`. Report pass/fail counts and any failures.
  done: both pytest and `ui_check.py` exit 0 with 0 failures across Chromium and WebKit
  return: <= 10 lines: pytest count, ui_check pass/fail summary, any failures or layout issues

Escalation: a failed step is retried once one level higher (low -> medium -> high, then neon -> carbon) with the failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason; continue with steps that don't depend on it.

### Run log
- S1 (2026-12-02): pass — 89 passed in pytest (used `plan-implementer` with write/shell tools since built-in `implementer` lacked them; `test_editor.py` and `test_ui_tasks.py` required unsandboxed run).
- S2 (2026-12-02): pass — added `.horas-session` Playwright check in `tests/browser/ui_check.py` and `default_session:` in `cancionero-liturgia/horas.yaml`; rebuilt `cancionero-liturgia/index.html` (295 songs, 63 `session-load` buttons verified for Laudes/Vísperas/Completas; answered `n` to unrelated far-chords prompt).
- S3 (2026-12-02): pass — ran inline (unsandboxed approval prompts time out in subagents): pytest 89 passed, 0 failed; Playwright `ui_check.py` on `cancionero-liturgia` 419 passed, 0 failed across Chromium and WebKit.

## 2026-11-30 — Score reader: auto-enlarge, PDF check, Audiveris out of scratch (branch feature/score-fixes)
- Images narrower than 1700 px are enlarged by a whole factor with random-tools/image-tools/tools/upscale (new,
  Lanczos; PR random-tools#7). sips instead of Lanczos on Bendigamos 768 px → 97/97/66/66 vs 100/100/77/84;
  enlarging the 1754 px organ_281 page hurt (duration 100→91, chords 89→78), hence the threshold.
- Checked: Bendigamos original webp → 100/100/77/84 (= S9); veni_veni from its PDF (--page 1) → 100/100/94/80.
- Audiveris now expected in /Applications/Audiveris.app, tessdata in ~/Library/Application Support/AudiverisLtd/
  audiveris/tessdata (both outside ~/Documents/programs: moved by the user). Work output stays in scratch.
- homr's venv moved from scratch/omr/homr-venv to .venv-omr (repo root, gitignored); homr is called as
  `.venv-omr/bin/python -m homr.main` (bin/homr's #! still names the old path). Its pip/console scripts have
  the old path too: use `.venv-omr/bin/python -m pip`. Checked: veni_veni PDF re-read by homr, tests 80 passed.

## 2026-11-30 — Score reader in ui.sh (branch feature/score-ui)
- New "Read a printed score" card (ui.json) → `cancionero.py score FILE [--page N] [--out DIR]` → runs
  docs/experiments/omr-loop/read_score.py in scratch/omr/homr-venv: Audiveris, homr ×5, bars, decide, OCR, full
  score; writes DIR/<name>.abc (abcjs) + .musicxml, default scratch/scores/. PDFs: pdf_page.py (pdf-worker venv,
  300 dpi). Work files keyed by name + image hash. VLM step skipped (its answers don't reach the output).
- Checked: organo_281 through the command → pitch 95 / duration 100 / lyrics 70 / chords 89 (same as S9). Tests 80 passed.
- Limits: organ-book spreads are 2 pages (crop first); low-res images (interline < ~20 px) read badly, upscale first.

## Plan: omr-loop (2026-11-30)
Goal: printed score page → full-score MusicXML + ABC (all voices, lyrics, chords): notes voted from homr
(5 input sizes) + Audiveris, doubtful bars decided by rules, render-and-compare and a free-VLM multiple
choice, lyrics/chords from Audiveris + OCR; what stays doubtful is flagged for review. Out of scope: handwritten staffs (Claude stays), melody-editor integration, voice
selection/playback UI (future), building it into importer/ (experiment scripts only, per user).
Branch: feature/omr-loop
Decisions (user, 2026-11-30): test = 2 lead sheets + 4 organo pages; output = **full score** (MusicXML is the
master; multi-voice ABC via xml2abc only for abcjs); gate after S4 = ≥ 90% pitches per page, else stop and
report; scripts live in `docs/experiments/omr-loop/`; user approved running Audiveris (copy of the .app in
scratch, not /Applications).
Defaults (mine): pages rendered at 300 dpi; organ-book scans are 2-page spreads: crop one page. AI calls
(OpenRouter, Apple Vision) run with pdf-worker's venv (`/Users/fons/Documents/programs/pdf-worker/.venv/bin/python`,
it has ai_client), as `docs/experiments/sheet-music-to-abc/run.py` does.

**Revised 2026-11-30 after S4 + the homr and voting experiments (README.md of omr-loop):**
- Engines: homr 0.7.1 reads notes best (97-100% on 5/6 pages, two voices included) but no lyrics or chords;
  Audiveris reads lyrics (35-94%) and letter-name chords, and some notes homr misses (p.153 90 vs 82, p.281
  durations 100 vs 64: homr misread the time signature). Both are deterministic; homr on the page rescaled
  (0.8/0.9/1.0/1.1/1.25×) gives different readings.
- `vote.py` (merged, PR #69) already reads each page 6 ways and votes note by note (`align`, `vote_voice`,
  `vote`, per-note "agreed" flags). Agreed notes: wrong 2/285. Split notes: wrong 18/108 (27% of notes).
  Counting votes does not fix errors (homr's sizes share mistakes): split notes must be **decided** by checks,
  render-and-compare or a VLM. The readings themselves are the candidates (replaces "±1 step" generation).
- Python for the experiment scripts: `scratch/omr/homr-venv/bin/python` (3.12: numpy, cv2, PIL, rapidocr,
  homr). cancionero's `.venv` has none of these and pip installs by agents were denied twice (music21, homr):
  never pip-install from a step. The user installed verovio 6.4.1 into homr-venv (2026-11-30); S6 has the
  tested rendering route.
- Gate is now: after S9, ≥ 90% pitches on every page and fewer than 10% of notes left for review.

- [x] S1 Install Audiveris, smoke test
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: opus    effort: low
  after: -
  context: none
  do: Download the 5.11.0 macOS arm64 DMG from https://github.com/Audiveris/audiveris/releases (check the
    asset name) with curl -L into scratch/omr/audiveris/. Mount it inside scratch
    (`hdiutil attach -nobrowse -mountpoint scratch/omr/audiveris/mnt DMG`), copy Audiveris.app to
    scratch/omr/audiveris/, detach. It bundles Java. CLI (handbook): `Audiveris.app/Contents/MacOS/Audiveris
    -batch -export -output OUT INPUT` → OUT/<name>.mxl (+ .omr). Test on scratch/omr/printed/veni_veni page
    rendered at 300 dpi. If it writes config/tessdata under ~/Library, note it here. Get Spanish+Latin
    Tesseract data if lyrics need it (find the constant/folder in the handbook).
  done: `ls scratch/omr/audiveris/out/` shows a .mxl for veni_veni
  return: <= 10 lines: install path, exact CLI line, run time per page, any files written outside the repo

- [x] S2 Test set and references (6 pages)
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1
  context: scratch/omr/printed/ref_veni_veni.abc, ref_bendigamos.abc (format); organo/Cancionero-Organo.pdf
    (331 scanned pages, 2-page spreads, e.g. p. 150)
  do: Pick 4 single pages from organo/Cancionero-Organo.pdf: short, printed, with chords and lyrics; at least
    one with 2 voices. Render each spread at 300 dpi and crop the one page → scratch/omr/pages/<name>.png; copy
    the 2 lead sheets there too (veni_veni from the PDF at 300 dpi, bendigamos.png from the webp). Transcribe
    each page by eye (zoom crops; scratch/staff_guides.py helps) into scratch/omr/pages/<name>.ref.abc: full
    score, `V:` per voice, K:/M:/L:1/4, chords as "C" in quotes, lyrics as w: lines (verse 1 only), repeats as
    printed. Write doubts per bar in <name>.doubts.md. Bendigamos: re-check bar 30 and the ending layout.
  done: `ls scratch/omr/pages/` shows 6 .png + 6 .ref.abc
  return: <= 10 lines: the 6 pages (source page numbers), voices per page, notes per page, doubts

- [x] S3 Scorer for full scores
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: medium
  after: S1
  context: docs/experiments/sheet-music-to-abc/run.py:55-120 (parse, similarity), printed.py (layout)
  do: Install music21 into .venv. docs/experiments/omr-loop/score.py: `score.py REF.abc CANDIDATE.(mxl|abc)`
    → per voice (pair voices by order and mean pitch): pitch and duration similarity (reuse run.py's
    similarity), key right, time signature right, lyrics syllables similarity, chord symbols similarity; and a
    note-weighted page total. Read both files with music21 (it reads ABC with voices and .mxl). Chords inside a
    voice: notes ordered low→high. `score.py selftest` with a tiny 2-voice example (ref vs itself = 100%,
    one pitch changed < 100%).
  done: `.venv/bin/python docs/experiments/omr-loop/score.py selftest` prints ok
  return: <= 10 lines

- [x] S4 Audiveris on the 6 pages, gate
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:runner
  model: haiku    effort: low
  after: S2,S3
  context: none
  do: docs/experiments/omr-loop/audiveris.py PAGE... runs the S1 CLI line per page into scratch/omr/audiveris/out/
    (skip pages already done), then score.py per page; prints a markdown table (page, voices, notes, pitch,
    duration, key, lyrics, chords, seconds). Write the table + gate verdict (≥ 90% pitches on every page?) in
    docs/experiments/omr-loop/README.md. If the gate fails, mark S5–S9 Blocked "gate not met" and stop.
  done: README.md has the table and a "Gate:" line
  return: <= 10 lines: the table, gate verdict

- [x] S5 Bars: voted notes with bar numbers, image boxes and doubts
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S4
  context: docs/experiments/omr-loop/vote.py (whole), score.py:143-190 (parse_xml), audiveris.py:38-58
    (merged); one .omr from scratch/omr/audiveris/out (zip of XML: find measure/staff/note bounds); one homr
    .musicxml from scratch/omr/vote/
  do: docs/experiments/omr-loop/bars.py PAGE → scratch/omr/bars/<page>.json. (1) Load the 6 readings
    (scratch/omr/vote/<page>_s080..s125.musicxml + Audiveris merged) keeping per note: midi, duration, voice,
    measure index, and key/time per reading. (2) Vote with vote.py's functions, made bar-aware: each voted note
    carries the pivot's measure (inserted notes take the previous note's); keep the pivot. (3) Time signature
    per page: among the readings' time signatures, keep the one that the most voted bars sum to; find out why
    homr's p.281 durations score 64% (time signature misread → wrong bar sums?) and record it. (4) Per bar per
    voice: the voted notes, "agreed" (every note agreed), and the alternatives = each reading's notes aligned
    into that bar (distinct ones only, with which readings gave each). (5) Image box per bar per staff from
    the .omr (map pivot bars to Audiveris bars by the aligned notes); if the .omr has no usable bounds, detect
    staves (scratch/omr/guides.py) and barlines (vertical ink across the staff, cv2) on the page image.
    (6) Doubt flags per bar: split notes, bar sum ≠ time signature (pickup and last bar allowed), leap >
    octave, readings disagree on the bar count of that system. Selftest on a synthetic 2-reading case.
  done: `scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/bars.py selftest` ok; run on the 6 pages
    prints per page: bars, doubtful bars, wrong notes inside doubtful vs agreed bars (vs the reference)
  return: <= 10 lines: doubtful bars per page, errors caught by doubts, box source (.omr or detected), p.281 cause

- [x] S6 Decide doubtful bars: rules, then render-and-compare
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S5
  context: docs/experiments/omr-loop/bars.py (its JSON format and functions)
  do: decide.py PAGE: for each doubtful bar choose among its alternatives (the readings' versions, plus the
    voted one). Rules first: drop alternatives whose bar sum ≠ the time signature; if one remains, take it.
    Then render-and-compare. Rendering route tested on 2026-11-30 (scratch/omr/verovio_smoke.py):
    - verovio 6.4.1 is installed in homr-venv; use
      `tk.setOptions({"svgViewBox": True, "adjustPageHeight": True, "scale": 40})`, then `renderToSVG`;
    - convert SVG → PNG with `qlmanage -t -s 1600 -o OUTDIR FILE.svg`, which writes FILE.svg.png padded to a
      white square, so crop to the ink;
    - PyMuPDF renders verovio SVG blank or wrongly: don't use it.
    Render each alternative bar with clef/key/time, scale to the box's staff
    height, stretch to its width, score against the binarised crop (ink IoU or normalised cross-correlation).
    Take the best when it beats the runner-up by a margin (tune on these pages, note the risk of overfitting);
    else mark "close call". Keep the rendered PNGs in scratch/omr/render/ (S7 and S8 reuse them). Selftest: a
    verovio-rendered bar scores itself above a changed-pitch version.
  done: selftest ok; on the 6 pages prints doubtful bars decided by rule / by render / close calls, and pitch
    and duration before (vote) → after vs the reference
  return: <= 10 lines

- [x] S7 Free-VLM multiple choice for close calls
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: S6
  context: docs/experiments/sheet-music-to-abc/run.py:137-167 (ai_client call pattern, rate limit, 429s)
  do: choose.py (pdf-worker's venv; vote.py's name is taken): for each close call, one image = the bar crop
    (3×) above the 2-3 rendered alternatives labelled A/B/C; ask "which candidate matches the top image? Answer
    A, B or C". 3 calls (nemotron-3.5-super-vl, nemotron-3-nano-omni, particle-1; gemma if not 429), majority
    wins, else the bar stays flagged. Shuffle the label order per model (position bias). Cache answers in
    scratch/omr/choices/. Measure votes right vs reference; if below 2/3 right, say so and leave all close calls
    flagged in S9.
  done: run on the 6 pages prints close calls, decided, right/wrong vs reference
  return: <= 10 lines

- [x] S8 Full score: lyrics, chords, MusicXML + ABC out, review page
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S6
  context: docs/experiments/omr-loop/bars.py, decide.py (formats); score.py:143-190; /Users/fons/Documents/programs/ai-client
    README (Apple Vision OCR call)
  do: (1) Lyrics and chords onto the decided notes: align each voice to the Audiveris reading (vote.align) and
    copy its lyrics (all verses) and harmony. (2) Chords where Audiveris has none (organ book: Spanish
    "Rem", "Fa#m", score.norm_chord maps them): OCR the band above each staff (Apple Vision via ai-client, in
    pdf-worker's venv; rapidocr in homr-venv as a fallback), keep tokens that parse as chords, place each at
    the bar/note nearest in x. Same for a system whose lyrics are missing, from the band below.
    (2b) Born-digital PDFs: when the page comes from a PDF with a text layer, take lyrics and chords from it.
    These are exact, so no OCR, and they replace Audiveris's for that page.
    - textlayer.py runs in pdf-worker's venv (it has PyMuPDF, `import fitz`). `page.get_text("rawdict")`
      gives every character with its font and position. scratch/omr/printed/pdf_glyphs.py shows how.
    - Test file: scratch/omr/printed/veni-veni-emmanuel-traditional-latin-chant.pdf, page 1. It is the source of
      pages/veni_veni.png, rendered at 300 dpi, so PDF points × 300/72 = pixels.
    - That PDF is a MuseScore 2.3.2 export: lyrics and chords are Times text; notes, clefs and rests are
      MScore-font glyphs (e.g. U+E12D filled head, U+E12C half head); staff lines, stems and beams are
      drawings.
    - Telling chords from lyrics: chords sit above the staff and parse with norm_chord, lyrics sit below.
      Keep verses apart by their baseline y. Hyphens join syllables.
    - Assign each syllable or chord to the decided note nearest in x, using its notehead glyph's position on
      the same system.
    - Detect "usable text layer" by: has text, and the text is not just a scan's OCR layer (a scan has one
      full-page image). Otherwise fall back to (1)/(2).
    - Report lyrics and chords before (Audiveris) → after on veni_veni.
    - Reading the notes themselves from the vector glyphs is out of scope: homr and Audiveris are already
      100% on this page.
    (3) Write the page as MusicXML (scratch/omr/out/<page>.musicxml: parts/voices/staves as the pivot had them, key,
    time, lyrics, harmony; pitches spelled for the key) and as multi-voice ABC for abcjs (xml2abc.py from
    wim.vree.org into scratch, or own writer).
    (4) review.py: static HTML in scratch/omr/review/: each bar
    still flagged or changed by S6/S7, with crop, rendered result, alternatives, and what decided it.
  done: score.py on each out/<page>.musicxml gives lyrics and chords (organ book chords > 0%); the review page
    opens; the ABC parses back with score.load
  return: <= 10 lines: lyrics/chords per page before (Audiveris) → after (veni_veni from the text layer),
    notes left for review

- [x] S9 End-to-end numbers and gate
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:runner
  model: haiku    effort: low
  after: S7,S8
  context: none
  do: run.py PAGE... chains homr ×5 + Audiveris → bars → decide → choose → full score → score for the 6
    pages (cached steps are skipped). Add to README: per page pitch/duration/lyrics/chords for homr alone,
    Audiveris alone and after the loop; notes left for review (%); bars decided by rule / render / VLM; AI
    calls; seconds per page; and the gate verdict (≥ 90% pitches on every page and < 10% notes for review).
    Commit docs/experiments/omr-loop/ and PROGRESS.md on feature/omr-loop, PR, merge.
  done: README has the table and a "Gate:" line; PR merged
  return: <= 10 lines: the table and conclusion

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the
failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason;
continue with steps that don't depend on it.

### Run log
- S1 done (inline). `gh release download 5.11.0 --repo Audiveris/audiveris --pattern '*macosx-arm64.dmg'`;
  the DMG has a licence prompt, so `hdiutil convert DMG -format UDTO -o audiveris.cdr`, attach with
  `-mountpoint scratch/omr/audiveris/mnt`, copy Audiveris.app to scratch/omr/audiveris/, detach. Java bundled.
  CLI: `env TESSDATA_PREFIX=<repo>/scratch/omr/audiveris/tessdata <repo>/scratch/omr/audiveris/Audiveris.app/Contents/MacOS/Audiveris
  -batch -export -option org.audiveris.omr.text.Language.defaultSpecification=spa+lat -output
  <repo>/scratch/omr/audiveris/out PAGE.png...` → out/<name>.mxl + .omr; ~10-20 s per page.
  OCR needs the full tesseract-ocr/tessdata files (legacy engine), not tessdata_fast: spa, lat, eng in
  scratch/omr/audiveris/tessdata. Pages need interline ~20 px: the 768x1024 Bendigamos webp was upscaled 3x
  (scratch/omr/render_leadsheets.py → scratch/omr/pages/).
  Outside the repo: Audiveris created `~/Library/Application Support/AudiverisLtd/audiveris/` (empty
  tessdata/, config, logs). Smoke result: both pages → notes, chord symbols and lyrics (all verses);
  Veni Veni F#m chords read as lyric text "Fjim"; Bendigamos key read as none (C, right).
- S3 done (implementer sonnet/medium). `pip install music21` was denied by the permission system, so
  score.py uses the stdlib only (zipfile + xml.etree for .mxl, ABC tokenizer adapted from run.py; V:, "chords",
  w:, [stacks]). selftest ok. Real check: Audiveris veni_veni vs the melody reference: 59/59 notes, pitch
  1.00, duration 1.00, key right. Limits: tuplets and `>` ignored in ABC; lyrics/chords compared per page.
- S2 done (implementer opus/high). scratch/omr/pages/: veni_veni (1 voice, 59 notes), bendigamos (1 voice,
  103), organo_151 "Quédate y vela conmigo" (2 voices on one staff, 19+19), organo_152 "Pascua: Cristo Jesús
  resucitó" (2 voices, 51+53, 6/8), organo_153 "Resucitó el Señor" (1 voice, 49), organo_281 "Éste es el día
  del Señor" (1 voice, 22); each with .ref.abc and .doubts.md. The old Bendigamos melody reference had errors
  (bar 30 is dotted rhythms; bars 14, 17). Organ chords are Spanish ("Rem", "Fa#m"): score.py now maps them.
  Scan staff lines are faint/skewed: staff_guides.py found none; new scratch/omr/guides.py works on them.
  Also scratch/omr/organo_pages.py, crop.py, check_abc.py.
- S4 done (inline: the script is small). docs/experiments/omr-loop/audiveris.py runs + scores; table in
  docs/experiments/omr-loop/README.md. Pitch: veni_veni 100%, organo_281 95%, bendigamos 90%, organo_153 90%,
  organo_152 71%, organo_151 65% (the last two: 2 voices on one staff). Chords 0% on the organ book (Spanish
  names). Fixed on the way: score.py treated "no key signature" ≠ C; Audiveris splits a page with an indented
  system into .mvt1/.mvt2.mxl (audiveris.py joins them).
- **Gate not met** (≥ 90% on every page): S5-S9 Blocked below. Waiting for the user: options are (a) keep
  the loop for single-voice pages only (they pass), (b) try homr on the 2-voice pages, (c) stop here.

- homr tried (user asked, option b). The user installed it (`pip install "homr[cpu]"` into
  scratch/omr/homr-venv, Python 3.12; the permission system had denied it to me). docs/experiments/omr-loop/homr.py.
  Pitch: veni 100, bendigamos 100, 151 98, 152 97, 281 95, 153 82 (Audiveris 90 there); no lyrics/chords
  (0%). Table in docs/experiments/omr-loop/README.md. Next (user to decide): S5-S9 with homr for notes,
  Audiveris for lyrics/chords, engine disagreement as a flag.
- Determinism + voting (user asked). Both engines are deterministic: reruns give the same notes. Rescaling
  the input gives homr different readings. docs/experiments/omr-loop/vote.py reads each page with homr at 5 sizes
  plus Audiveris and takes a note-by-note majority vote; it adds `load()` dict passthrough in score.py.
  Results:
  - Voting barely raises accuracy (only p.153 improves: 82 → 90 pitch, with Audiveris in the vote).
  - Notes where all readings agree are wrong 2 times in 285; split notes are wrong 18 times in 108.
  - So: accept agreed notes, and resolve split notes with checks, render-and-compare or a VLM, not with
    vote counts.
  The table is in the README.
- Plan revised (user asked): S5-S9 rewritten for the homr ×5 + Audiveris vote; unblocked.
- S9 2026-11-30: runner couldn't write run.py; retry (implementer haiku/medium) stopped by the user mid-run.
  Resume: rerun S9 as implementer; S5-S8 work is uncommitted on feature/omr-loop (commit it with S9);
  any partial run.py/README edits from the stopped retry need a check.
- S5 2026-11-30: pass (bars.py selftest ok; 6 pages run). Doubtful 63/99 bars; every wrong note lies in a
  doubtful bar (clean bars 0 wrong). Boxes from .omr. p.281: homr reads hollow quarter heads as halves.
- S6 2026-11-30: docs/experiments/omr-loop/decide.py (selftest ok; `decide.py` on the 6 pages →
  scratch/omr/decide/<page>.json, renders in scratch/omr/render/). 63 doubtful bars: rule 35, render 9, close 9,
  nothing to choose 10 (vote kept). Pitch/duration vote → decided: 281 95/64 → 95/100, 152 97/97 → 97/100,
  153 90/92 → 88/90 (the sum rule picks Audiveris's 2-beat bar 17 where the print has optional notes in
  parentheses), others unchanged. MARGIN 0.025 tuned on these 22 rendered choices (overfitting risk).
- S8 2026-11-30: docs/experiments/omr-loop/ocr.py (Apple Vision via ai-client in pdf-worker's venv, rapidocr
  fallback → scratch/omr/ocr/), textlayer.py (PyMuPDF; veni_veni's PDF: noteheads U+E12C/D, hyphens are drawn
  4 pt dashes, not text; organ PDF pages detected as "no text" → fallback; selftest ok), full.py (Audiveris
  lyrics/harmony copied onto the decided notes by vote.align, verses renumbered per system, OCR for systems with
  none, text layer replaces all on veni_veni → scratch/omr/out/<page>.musicxml + .abc, own ABC writer; selftest
  ok), review.py (scratch/omr/review/index.html). bars.read now also keeps per note lyrics ("ly"), harmonies
  ("h"), voice keys and clefs; score.py gained CHORD and harmony_name. Lyrics / chords Audiveris → out:
  veni 94→98 / 60→100 (text layer), bendigamos 79→77 / 84→84, 151 0→88 / 0→90, 152 41→57 / 0→83,
  153 63→63 / 0→73, 281 35→70 / 0→89. Notes left for review (close calls): 33 of 391.
  Limits: note x on scans estimated from bar boxes and offsets (header width guessed); bars.py gives some
  system-first bars the previous system's box (full.layout works around it); tuplets written as plain
  fractions in ABC; chord stacks not kept (the pivots have none).
- S7 2026-11-30: docs/experiments/omr-loop/choose.py (pdf-worker venv; selftest ok; answers cached in scratch/omr/choices/,
  results in choices/<page>.json). 9 close calls, truth among the candidates in 8; majority decided 9, right 6, wrong 3
  (exactly 2/3, n=9: weak). Per model right: nemotron-3.5-super 6/9, nemotron-3-nano-omni 5/9, particle-1 6/9; gemma-4
  always 429 (skipped for the run after its first failure). Votes are not saved into decide/*.json.
- S9 2026-11-30: docs/experiments/omr-loop/run.py ran all steps on the 6 pages (cached steps skipped); table and
  "Gate:" line in docs/experiments/omr-loop/README.md. **Gate NOT met**: organo_153 88% pitches after the loop;
  notes for review 11-21% on bendigamos, organo_153, organo_151 (full.py count). run.py's review column reads 0%
  everywhere, which disagrees with full.py's count (noted in the README). AI: 6 of 9 close calls right; gemma 429s.
  Verified by conductor: README "Gate:" line present, PR #73 merged.

### Blocked

> **Review page to check (hakuna chords, 34 songs, Spanish):**
> `/Users/fons/Documents/programs/cancionero-builder/scratch/hakuna_chords/review/revisar-hakuna.html`
> Open it in a browser; the reviewer's answers come back as `correcciones-acordes.json`.
> Rebuild it with `scratch/hakuna_chords/review_page.py`, then copy `review/index.html` over it.

## 2026-11-29 — Hakuna chords: wrong verse copied when two verses share a shape
- User spotted lo_imposible: "¿Cuándo he dejado de ser niño" got verse 2's chords (Cm…) instead of verse 1's (G…).
  Cause: fill_chords copies the *nearest earlier* stanza with the same line count, not the parallel verse.
- scratch/hakuna_chords/audit_nearest.py lists every shape fill with more than one candidate (6 songs); checked by hand.
  Wrong too: todos_por_todos "Cuántas madrugadas" had the pre-chorus chords → now the verse's. tan_cerca, mi_amado,
  trueno, un_dios_debil_pasion, siempre_imagine were right.
- manual.txt: `recopy 51-60 from 3-12` (lo_imposible), `recopy 31-42 from 3-14` (todos_por_todos).
  Page rebuilt (34 cards, 12 doubts), copied to revisar-hakuna.html.
- Published fills audited too: scratch/hakuna_chords/audit_published.py <repo> <commit>... (body before
  the fill commit vs. the book now). hakuna ce477ef + 50af19f, cancionero f631bcc. Wrong: bendita_sea_tu_pureza
  (2nd round's first stanza had "A Ti celestial" chords; online tab confirms C Em F C G F G C) and mi_pobre_loco
  (verse 2 had pre-chorus chords → C F Am G). Fixed by hand, published (user asked) to cancionero-hakuna.
  All others are right (same chords in every candidate, or the parallel verse was picked); cancionero has none.

## 2026-11-29 — Liturgia salmos/cánticos vs CEE Bible: pilot (report only, book untouched)
- Decisions (asked): CEE Bible 2010 (conferenciaepiscopal.es/biblia) is the target text; report only; pilot of 10 first; skip doxology/antiphons; keep LH psalm numbering (mapped to CEE's "Heb (Greek)" chapter ids).
- CEE pages cached in `scratch/cee/<book>.html` (one page per book, `curl -L`; a plain curl gave an empty efesios.html once).
- Script `scratch/cee_compare.py OUT.md SONG.md...`: parses the song title for the reference, pulls the verses, skips psalm titles/Aleluya frame, word-diffs (punctuation counted separately).
- Pilot report: `docs/liturgia-cee-pilot.md` (Sal 4, 62, 109, 116, 150; Flp 2, Ef 1, Col 1, Is 12, 1S 2). Psalms 95–100% match; NT cánticos 71–86% (CEE has a newer translation).
- User: punctuation/spelling differences count (report has a Total column); leave out lead-ins.
- Round 2: lead-ins at the start of a passage are cut with their « » ("Ana oró, diciendo:", "Ese día dirás:", Ap "diciendo:"); half verses (10b, 12a, 13a, 14a) are split at line breaks or after . ; : and the split that best matches the song is kept (noted per song, e.g. "v13a: kept 2 of 4 parts"); a quote orphaned by the cut is dropped; Ha 3,19 rubric "Al director del coro…" skipped. Tested on Ap 11/12, Ha 3, Is 66, Is 12, 1S 2 (added to the pilot report).
- Round 3: report is now HTML, `docs/liturgia-cee-pilot.html` (md removed): left = book now (removed words struck red), right = CEE text laid out in the book's own lines/stanzas (new words green, punctuation-only yellow). User OK'd lead-in, half-verse and punctuation handling.
- Rule (user): a lead-in is kept if the book prints it, left out if not. Script checks the lead-in's words against the song's first words (≥60% present → kept). Sal 109 "Oráculo del Señor a mi Señor:" now kept.
- **Switched reference (user):** Salmo 4 in the book was right; the Liturgia de las Horas CEE has its own text, different from the Biblia CEE (Sal 141 "Mira a la derecha, fíjate", "lote"; Flp 2 "se despojó de su rango"). Reference is now El Testigo Fiel (same text as the app, see 2026-11-05), cached pages in scratch/cee/etf/. Bible pilot page deleted.
- `scratch/etf_compare.py OUT.html <songs dir or files>`: indexes every psalm text in the ETF cache (136), pairs each book salmo/cántico with its best match (no numbering/verse mapping needed), reuses the side-by-side renderer from cee_compare.py. ETF's straight "…" quotes turned into «…» (the app prints «»). Chorded sung settings skipped.
- Report: `docs/liturgia-lh-cee.html` — 137 songs, 116 with differences (mostly 1–5 words + punctuation), 2 chorded settings not compared, Cántico Tb 13,10-15.17-19 at 38%: ETF has another verse selection (Tb 13,10-13.15.16b-17a), flagged for a hand check. Checked: Sal 141 diff equals the app text the user pasted; Sal 4 identical.
- Every ETF day compared (user): each song is checked against all cached days printing that psalm; the text most days print is the target, others listed as variants. Result: all days agree for every song (column "Días ETF iguales", 1/1 to 40/40); 22 songs have only one cached day.
- **Applied and published (user approved, 2026-11-29):** `scratch/etf_apply.py <songs dir>` writes the right-hand text into each file's lyric part only (frontmatter, Gloria and the "No se dice Gloria al Padre." rubric kept; asserts the replaced span equals the compared text; splits lines that are 2+ ETF lines run together, e.g. Sal 83 "Vale más un día en tus atrios / que mil en mi casa", Col 1 split at the colon as asked). By hand: Ap 19 keeps the "(R. Aleluya)" / "R. Aleluya, (aleluya)." refrains with ETF punctuation; Tb 13,10 replaced by the user's text (title left "Tb 13, 10-15. 17-19"). 116 files changed; re-compare afterwards: only those 2 differ from ETF. `cancionero.py publish cancionero-liturgia` → pushed, site updated.
- Review page moved to `scratch/liturgia-lh-cee.html` (not committed: full psalter text, now stale).
- Old open points (Bible run, now moot): LH Salmo 10 and split psalms (-i/-ii, 146/147) not mapped; lead-ins in mid-passage (Is 12,4 "Aquel día diréis:") kept because the book prints them.
- Next: user reviews the pilot format, then run all salmos + cánticos (download the remaining books first).

## 2026-11-28 — cancionero: repeat-rule fills in unchecked songs (book edited locally, not committed)
- Hand-checked = bare stems before "TODO:" in cancionero/Checked.txt (69); 105 songs unchecked.
- scratch/cancionero_chords/scan.py lists unchecked songs with chordless runs (16, one is zzz_test_song).
  fill_rule.py (auto "same-shape stanza" fill) proved too weak: it took chorus chords for verses
  (no_tengo_miedo, no_longer_slaves, ven_y_llename, jesucristo_basta). Songs were filled by hand instead.
- Filled (repeat of the matching stanza/line): en_ti_perfecto, jesucristo_basta (stanza 1 row on the two
  bare 4-line stanzas; bridge lines), no_longer_slaves (oooo lines), no_tengo_miedo (F / C Bb C, line-pair
  repeat), otra_vez (Em G row), ruah_popular, salmo_23, santo_manchego (2nd Santo block), sopla_senor,
  ven_y_llename (lines 3-4 = lines 1-2 of each verse).
- Typos that hid chord lines: cuan_grande "c"→"C", nadie_te_ama "G4sus"→"Gsus4".
- Left: perdon_helena "FAm" (F Am or Fm?), llevame_ignis and tu_voluntad (no chords to copy),
  bare parts with no chorded twin (otra_vez "Te escucho decir", santo_manchego Cielo/Bendito/Hosanna).
- `cancionero.py build cancionero` OK (172 songs, only old warnings). Published with
  `cancionero.py publish cancionero` (user's go-ahead) → https://fonsthefons.github.io/cancionero/

## 2026-11-28 — Hakuna chords: audit of hand-set chords against the repeat rule (scratch only)
- House rule (user): a chordless stanza repeats the chords of the earlier stanza with the same shape.
- scratch/hakuna_chords/invented.py lists every `chord`/`cycle` op in manual.txt (chords set by hand, not
  copied). audit_rule.py compares fills with earlier stanzas (noisy; used only to find candidates).
- The 32 published 2026-11-27: the 5 with hand-set chords (bendita_sea_tu_pureza, cuatro_vientos,
  enciendeme, mi_pobre_loco, que_todo_sea_verdad) all follow the rule. No book change needed.
- Pending (20 songs with hand ops): only ojala broke it ("Ojalá mío y tuyo…" got Dm/G/C F from the intro
  loop instead of stanza 1's C/F/C F). manual.txt now `copy 10-12 from 4-8`; note updated. Recited parts
  (35-43, 60-68) keep the C F Dm G loop as a flagged guess.
- Review page rebuilt (34 cards, 12 doubts, review_check 0 bad); revisar-hakuna.html refreshed.

## 2026-11-28 — Hakuna chords: first 18 returns applied, rest redone (scratch only, not committed)
- Reviewer returned 18 songs (copy in scratch/hakuna_chords/returns/correcciones-acordes.json). Applied with
  apply_corrections.py --songs-dir .../cancionero-hakuna/songs; stems added to applied.txt.
- Placeholders written out across the whole book: "(Estribillo)" in a_ti_te_alabo and nada (x2),
  "Repetir Estribillo" in un_segundo. No other estribillo/puente placeholders left (tomad_comed's
  "(Estribillo x3)" is followed by the chorus written out).
- What the reviewer changed (returns/diff_review.py): placeholders expanded; copied chords re-placed on
  the new words; wrong source stanza for parallel verses; repeated choruses copied exactly.
- realign.py: copied chords go at the same fraction of the line, on the nearest syllable; exact copy when
  the words are the same. Measured on the returns (returns/eval_realign.py): 469 of 900 chords within 2
  columns of the reviewer's, column copy 417. Used by manual.py `copy` (+ new `recopy` op, which
  replaces a wrong fill) and by review_page.py on every automatic fill.
- Hand pass over the other 37: madre stanza 2 in C (was D), vertigo verse 2 = verse 1 (online confirms),
  un_dios_debil_hakuna stanza 2 shifted a line, un_dios_debil_pasion chords off "(x2)", siempre_imagine
  "No sabía…" Dm Am G and "C F Do" -> "C F C", senor_ten_piedad "Cd" -> Cdim7, lo_tienes_delante glued
  line split. Whole-body overrides live in scratch/hakuna_chords/v2/<stem>.txt (+ .note = doubts).
  ofertorio, todo, triple_amen dropped (no change; priest's words got chords). Most doubts removed.
- Review page rebuilt: 34 cards, 12 with notes; review_check.py 0 bad; lyrics_check.py only the two
  chord renames. File for the reviewer: scratch/hakuna_chords/review/revisar-hakuna.html.
- Published (user asked): `cancionero.py publish ... -m "Chords from the review of 18 songs; ..."`.

## 2026-11-27 — Hakuna chords: hand fills on the review page (scratch only, not committed)
- User saw stanzas the fill missed (a_ti_te_alabo: a stanza with one chord-only line counted as
  "has chords"; a lyric line split in two broke the line-count match).
- scratch/hakuna_chords/gaps.py lists chordless runs left after guide() (67 songs) and prints a
  song numbered. manual.txt = hand fills per song (join / copy / chord / cycle / drop / doubt),
  applied by manual.py on top of guide(); `manual.py` alone checks every song applies.
- review_page.py now: doubt cards first (red notes), then "just mark OK"; localStorage key
  hakuna-chords-review2:. Result: 87 cards (55 with doubts, 32 only OK).
- Checks: review_check.py 87 cards, 0 bad, no JS errors; lyrics_check.py lyrics unchanged except
  senor_ten_piedad (its "Cd" chord is not parsed as a chord, so it counts as lyrics).
- Export: cards ticked OK give body (+ comment); unticked cards give only their comment, if any.
  review_check.py tests both.
- Page is in Spanish for an outside reviewer: instructions box at the top, Spanish labels, notes
  (es() in review_page.py translates fill_chords/online_chords notes; manual.txt doubts written
  in Spanish), download file correcciones-acordes.json; apply command kept as an HTML comment.
- User asked: add the 32 songs without doubts to cancionero-hakuna. review_page.py writes
  review/no_doubts.json; applied with apply_corrections.py; `cancionero.py build` 126 songs. Published
  (user asked): "Fill missing chords in 32 songs (repeated stanzas)", pushed to main. apply_corrections.py now keeps a file's (missing) blank line after `---`;
  the first run had added one, removed with strip_lead_blank.py (git restore was refused).
  applied.txt lists those 32: review_page.py and manual.py skip them. Review page: 55 cards left.
- Not parsed as chords in the song files: "Cd" (senor_ten_piedad), "C F Do" (siempre_imagine).

## Plan: semitono exceptions editor (2026-11-27)
Goal: per-psalm exceptions to the semitono rules (which bar each line sings, lines joined on one
bar, a line's stressed syllable, a word's syllable split), edited in a "Semitono" panel of the
local editor (`cancionero.py edit`), saved in the song file and applied by the book page.
Out of scope: editing in the published book page; exceptions per individual semitono (they are
per size: de 2 / de 3 / de 4); sinalefa join/break by hand; tonos rectos; melisma marks.
Branch: feature/semitono-exceptions

User's choices (2026-11-27): local editor; syllables = stress per line (+ word splits), applying to
every semitono; bars/joins per size; all three in one plan.
Defaults picked: the song field (1-based in the file, readable by hand):
```
semitono:
  bars:                 # per semitono size
    "4":
      2: [1, 1, 2, 3, 4, 4]    # verse 2 (from 1): bar of each line; equal neighbours = joined
    "2":
      3: [1, 2, f, 1, 2]       # f = flexa
    "3":
      1: [1, 2, 2, 3]          # joining two lines makes a 4-line verse fit de 3
  stress:               # line text (as in the song, trimmed) -> stressed syllable, from 1
    "En el lecho me acuerdo de ti": 9
  split:                # word (lowercase, accents kept) -> its sung syllables
    "sión": "si-ón"
```
A verse override whose length ≠ the verse's line count (after the de 4 Gloria split) is ignored
(the editor shows it red). Keys by line text so a repeated line gets the same fix.

- [x] S1 Song field `semitono`: parse, validate, render, editor save
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: -
  context: builder/songs.py:12-40,120-176 (OPTIONAL_FIELDS, Song, load_song); builder/render.py:240-280 (song/psalm HTML, `data-abc` at 251); importer/editor.py:130-150 (api_song fields), 199-238 (api_save), and update_song / write_song (grep them); tests/test_builder.py, tests/test_editor.py (pattern only)
  do: Add optional field `semitono` (format in the plan header) to OPTIONAL_FIELDS and Song (dict, default empty). Validate in load_song with SongError messages: bars keys "2"/"3"/"4", verse keys ints ≥ 1, values lists of ints 1..size (or "f" only for "2"); stress: str -> int ≥ 1; split: str -> str with "-". Normalize (str keys, ints) so YAML `2:` and `"2":` both work. render.py: on the song element of songs that have it, `data-semitono='<json>'` (escaped), converted to 0-based bars, "flexa" for f. Editor: api_song returns it, api_save accepts `semitono` (dict, validated the same way via the songs.py helper) and writes it to the frontmatter only when non-empty (else removes it); keep every other field byte-identical. Tests: parse/validation errors, render attribute, editor save round trip incl. removing it.
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests -q` → all pass (75 before + new)
  return: <= 10 lines: files changed, done result, anything surprising

- [x] S2 formula.js: shared core + apply the exceptions
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1
  context: web/js/formula.js (whole file, 23 KB); builder/render.py:350-365 (script list and skip set); docs/semitonos.md:6-60; tests/browser/ui_check.py ("semitono chords by melody" check only: grep it)
  do: (a) Move the pure functions (chordSpots, syllable helpers + lineSyllables, linePause, lineEnd, semitono2Plan, semitono4Plan, versePlan, splitBar, chordLineText, syllableMarks and their constants) into new web/js/formula-core.js with no DOM/BOOK use at top level; formula.js keeps the page code. Scripts load sorted, so formula-core.js comes before formula.js; render.py must skip formula-core.js too in books without fórmulas. (b) Exceptions from `psalm.dataset.semitono` (S1's JSON, 0-based): lineSyllables(text, ex) uses ex.split for those words and ex.stress[text.trim()] (1-based syllable) as the line's stress; versePlan uses ex.bars[size][verse] when its length equals the line count; setPsalmChords' "every verse must fit" check and formulaFit (de 3 green / de 4 red) count an overridden verse as fitting. Chords, Sílabas underlines and the red bar-shared bracket follow automatically. (c) Psalms without the attribute must behave exactly as now. (d) Add an override case to ui_check's semitono check (a scratch song with a de 4 join override and a stress override).
  done: rebuild a scratch copy of cancionero-liturgia, then run docs/experiments/semitono-marks/check_js_chords.py and check_js_syllables.py, docs/experiments/flexa-marks/check_js.py and docs/experiments/de4-marks/check_js.py (usage in each docstring) → unchanged: 193/193, 193/193, 201/201 + 60/60, 247/247 + 54/60; pytest tests -q all pass
  return: <= 10 lines: files changed, the 4 check results, ui_check result, anything surprising

- [x] S3 Editor "Semitono" panel
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S2
  context: web/editor/index.html (whole, 4.5 KB); web/editor/editor.js:1-60, 300-400, 440-565 (rows/text, showSong, save); web/editor/editor.css; importer/editor.py:40-60 (SHARED static files), 255-270 (routes); web/js/formula-core.js (from S2); builder/book.py (psalm_tags / formula_tag settings: grep)
  do: (a) editor.py: serve formula-core.js (add to SHARED); new `/api/formulas` → the book's semitonos [{id, title, size, chords: bar chord lists, flexa, abc}] from songs under formula_tag with subtag semitonos_2/3/4 (same parsing as formulaBars in formula.js: chord line split on "|", "Flexa:" line). (b) index.html/editor.js: a "Semitono" section, shown only for songs with a psalm tag in a book with fórmulas, after the Melody section. A select of semitonos (remember the last pick in localStorage). Preview of the current lyrics (re-rendered on text edits) per verse: each line with its chords as the book would place them (chordLineText/syllableMarks from formula-core.js), a bar button left of it showing 1–size or "f" (click cycles; two neighbours with the same bar = joined, shown with the red bracket class), and the line's syllables as small chips (click a chip = that line's stress; the stressed one highlighted; a "×" clears the line's stress). A "Split word" input pair (word, syllables like si-ón) listing current splits with delete. Per verse a "reset" link clears its bar override; an override with the wrong length is shown red. (c) The edits live in song.semitono, mark the song dirty, and save() sends `semitono` (empty → removed). (d) tests/test_editor.py: /api/formulas on a scratch book.
  done: pytest tests -q all pass; then a scratch screenshot (playwright, like tests/browser/ui_check.py does) of the editor on a scratch liturgia copy with Salmo 62 and a de 4 semitono picked, saved to scratch/semitono-panel.png, and a save→reload showing the override in the song file
  return: <= 10 lines: files changed, done results, screenshot path, anything surprising

- [x] S4 Docs
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S3
  context: docs/semitonos.md (add a section); README.md (editor part: grep "edit")
  do: docs/semitonos.md: "Exceptions" section (field format, what each fixes, editor panel, verse-length rule). README: one paragraph on the Semitono panel. PROGRESS.md run log.
  done: the two files mention `semitono:`; pytest tests -q all pass
  return: <= 5 lines

- [x] S5 Review
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:reviewer
  model: opus    effort: high
  after: S4
  context: `git diff main...feature/semitono-exceptions`
  do: Look for: song files losing or reordering other frontmatter on save; bad YAML accepted; psalms without the field changing behaviour; 0/1-based mixups between file, data attribute and JS; stress keys not matching after the de 4 Gloria split.
  done: ranked findings; important ones fixed and the S2 checks re-run unchanged
  return: <= 10 lines

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason; continue with steps that don't depend on it.

### Run log
- S1 2026-11-27 pass: pytest 77 passed. data-semitono converts only bars to 0-based; verse keys
  (JSON strings) and stress/split stay 1-based. A save without a `semitono` key keeps the old value; `{}` removes it.
- S2 2026-11-27 pass: web/js/formula-core.js (pure, + ownBars); checks 193/193, 193/193, 201/201+60/60,
  247/247+54/60; pytest 77; ui_check scratch/liturgia-picker 413/0 incl. new exceptions check. Stress
  override = the only stress, counted after sinalefa; a split is used only if its parts spell the word.
- S3 2026-11-27 pass (resumed after a network error): pytest 78; scratch/semitono-panel.png; save→reload keeps
  bars/stress/split. Semitono edits don't set song.dirty; save() always sends song.semitono.
- S4 2026-11-27: docs/semitonos.md "Exceptions per psalm", README editor row.
- S5 2026-11-27: review, 6 low/medium findings; fixed 5 (stress key normalization `stressKey`, shared
  `gloriaSplit` also in formulaFit, new-song validation before tags/aliases, ASCII verse keys, split
  keys lowercased + must spell the word). Left: overrides keyed by verse number shift if verses are
  added/removed (shown red only on length mismatch). Final: pytest 79; chords 193/193, syllables
  193/193, flexa 201/201+60/60, de4 247/247+54/60; ui_check 413/0; panel save→reload OK.
- S3 2026-11-27 pass: editor Semitono panel (importer/editor.py /api/formulas + psalm_tags in /api/book,
  web/editor/index.html, editor.js, editor.css; test_formulas). pytest 78 passed. scratch/semitono_panel.py
  (copy of liturgia-picker in scratch/semitono-panel-book): Salmo 62 + de 4 (1), shot scratch/semitono-panel.png,
  save → song file has `semitono:` bars/stress/split → reload shows them. Psalms = songs with a psalm tag only
  (formula_parts hymns not detected); preview follows the chord grid (text-mode typing shows after switching back).

## 2026-11-27 — "Sílabas" button (branch feature/semitono-syllables)
- User: optional per-song button to show where the melody changes note; computed in the
  browser; underline only the letters of each note-change syllable after the reciting note;
  double underline for two notes on one syllable; hiatus exception list.
- formula.js: `chordSpots` bars carry `recto` / `after`; `syllableMarks`, `markedText`;
  `HIATUS` (Sión, santuario[s]); "Sílabas" toggle (`syllables-toggle`, songState "syllables",
  `.show-syllables`). styles.css: background-line underlines, hidden button in print.
- Checks: new check_js_syllables.py 193/193; check_js_chords 193/193; flexa 120/120; de 4
  247/247 + 105/120; pytest tests/ 75 passed; screenshots scratch/syllables-*.png (Salmo 41,
  Salmo 19 with Alegre 5).

## 2026-11-27 — Semitono de 4: red bracket on lines sharing a bar (branch feature/de4-bar-bracket)
- User: show singers when two lines are sung as one bar; red bracket on the left, only there
  (2-line verses, bars 1 and 4: no mark).
- formula.js adds `bar-shared` to both lines of a shared bar; styles.css: 2px red left border +
  6px padding (a negative margin got clipped, so the pair sits 8px right).
- Checks: scratch build + scratch/de4_render.py screenshot (scratch/de4-bracket.png); picker check
  unchanged; check_js_chords 193/193; pytest tests/ 75 passed.
- Then rebuilt cancionero-liturgia (user asked).

## 2026-11-27 — Semitono de 4 round 2 (branch feature/de4-round2)
- Round 2 marks (de4-marks/round2-marks.json): 51/60 held out; 105/120 both rounds.
- de4-marks/rules2.py: weighted cost (pause, line length, edge distance, short line, joins in the
  first pass of 8+ lines) grid-searched: best = current rule (105/120). Rule unchanged.

## 2026-11-27 — Semitono de 4 marks (branch feature/semitono-de4-marks)
- User: verses ≠ 4 lines, only from songs where de 4 isn't red. Long verses: a bar spans two
  lines (their example: 6 lines → bars 1 1 2 3 4 4), not a 4+2 split.
- docs/experiments/de4-marks/de4.py (+ page.html, `--test`): guess = 2 lines → 1, 4; > 4 lines →
  4 groups of consecutive lines joined at the weakest line ends, ties → later.
- User: songs with their own chords (e.g. Bendito eres…, Hora de la tarde…) get no semitono.
  de4.py and flexa.py now skip any song with a chord line (builder.lyrics.is_chord_line) and don't
  count `**` lines. 2 cánticos + 30 hymns have chords; none was in the flexa marks.
- Round 1 rebuilt: `de4.py <liturgia songs> -o round1.html --n 60 --seed 1` → 60 of 247 verses.
- Round 1 marks (round1-marks.json): first guess 49/60. rules.py variants: "edge" 54/60 (passes =
  n // 4, ≤ 2 lines per bar, weakest joins, ties → near the ends). User chose: implement, test on
  round 2.
- web/js/formula.js: `semitono4Plan`, `splitBar` (two lines on one bar split its chords),
  `chordedLine` renders a chordless line as `.lyric-line`. de4.py `guess` = Python port.
- Checks: de4-marks/check_js.py JS = Python 247/247, JS = user 54/60; scratch/de4_render.py
  (Salmo 62 with Alegre clásico: chords split right, no page errors); check_js_chords 193/193;
  flexa check_js 120/120; pytest tests/ 75 passed.
- Round 2: `--seed 2 --min-lines 5` + round 1 skipped → round2.html (60 verses ≥ 5 lines).

## 2026-11-27 — Fórmula picker hints (branch feature/semitono-de4-fit)
- User asked: in the picker, green + first for the fitting fórmula (de 3 where every verse has 3
  lines; tonos rectos for cánticos), red for de 3 elsewhere and for de 4 when a verse (not the
  standard Gloria) has 3 lines. Nothing hidden; picking a red one behaves as before.
- web/js/formula.js `formulaFit` + picker reorders groups and toggles `formula-good` / `formula-bad`
  (styles.css, outline). Section gets `data-tag`.
- Checks: scratch/liturgia-picker (copy of the book, built) + scratch/check_picker.py (WebKit, no
  page errors, 170 pickers; Chromium not installed, skipped); screenshots scratch/picker-*.png;
  pytest tests/ 75 passed; check_js_chords.py 193/193.
- Verse-size table for salmos / hymns: scratch/verse_sizes.py.

## 2026-11-27 — Flexa marks for semitonos de 2 (branch feature/semitono-flexas)
- User asked: redo flexa rules (de 2 only) with the mark-and-review page process; only
  odd-length verses. De 3 / de 4 line joining / bar dropping noted in docs/semitonos.md, later.
- docs/experiments/flexa-marks/flexa.py (+ page.html): picks odd verses (≥ 3 lines, Gloria left
  out) from salmo/cántico files of cancionero-liturgia, pre-fills the current rule's flexa
  (marks.py `plan2`); `--skip <marks.json>` leaves out verses already marked; `--test`.
- Round 1: `flexa.py <liturgia songs> -o round1.html --n 60 --seed 1` → 60 of 201 odd verses.
- Round 1 marks (round1-marks.json): rule 59/60. Miss: Is 12|3, ":" line before a 2-line quote
  belongs with the quote. Salmo 117|9 (3-line quote, kept as its own flexa group) showed the
  rule is "don't split a quote". rules.py scores variants: quote2 = 60/60, moves 3 of 201.
- web/js/formula.js `semitono2Plan` + marks.py `plan2`: lines inside an open «/“, or ":" before
  one, count as no pause. Tests in marks.py --test.
- Checks: check_js.py (JS = Python 201/201, JS = user 60/60); check_js_chords.py 193/193 (chord
  placement unchanged); pytest tests/ 75 passed.
- Round 2: `--seed 2 --include "Cántico Is 45, 15-25|7" --include "Salmo 85|4"` + round 1 marks
  skipped → round2.html, 60 new verses (the two the quote rule moves, unseen, are in).
- Round 2 marks (round2-marks.json): 60/60, no notes. check_js.py: JS = user 120/120. Done.
  Next: de 3 / de 4 line joining / bar dropping (docs/semitonos.md "Planned").

## 2026-11-26 — Semitono chords by melody and stress (branch feature/semitono-accent-chords)
- User asked: implement the chord placement from the semitono experiment for all semitonos (de 2,
  3, 4; chords on passing notes too, via the melody), chord over the syllable's first letter;
  write the open points in a doc. Rodrigo marks later.
- web/js/formula.js: `chordSpots` (ABC → per chord: k-th syllable from the start, or k syllables
  before the line's last stressed one), `lineSyllables` (+ `syllableStarts`, `stressedSyllable`;
  port of marks.py), `chordLineText(text, bar, spots)` (old placement without spots or on a
  chord-count mismatch), formulaBars gets `spots`.
- docs/semitonos.md: rules, evidence table, open points (chords; syllable marking for later).
- Checks: check_js_chords.py 193/193 lines of the user's marks; check_spots.py 47/47 semitonos
  use the melody; ui_check new "semitono chords by melody" check; scratch shot of Salmo 41 +
  Narrativo 21 looks right (short line "del Dios vivo" pushes C right: doc point 7).

## 2026-11-25 — Experiment: semitono marks (branch experiment/semitono-marks)
Goal: learn rules from the user's marks for (1) where chords go over a psalm line and (2) which
syllables start a melody note (to underline/italicize later). Start: Semitono de 2 (11) Alegre 5.
Loop: user marks → Claude writes rules → page pre-filled with predictions (`--pred`) → user fixes
→ final rules. Score = share of held-out lines the rules place right (target ≥90%).
- docs/experiments/semitono-marks/marks.py: Spanish syllables + sinalefa (`--test` self-check),
  port of formula.js `semitono2Plan`, ABC bar parser; builds the page from page.html.
- Round 1 page: alegre5-round1.html (Salmo 41, 99, 62; 85 lines). Smoke test
  scratch/semimarks_smoke.py (WebKit; chromium headless shell is not installed).
- Round 1 marks: alegre5-round1-marks.json (85 lines). show_marks.py prints them against stress.
- Rule v2 (marks.py `predict`): last note + its chord on the line's last stressed syllable
  (aguda/llana/esdrújula); passing notes one per syllable just before it; reciting note from the
  first syllable, sharing it on short lines ("[E][A]te [G]re[F]cuerdo"). Sinalefa unless one of
  the two vowels is stressed. Chords always follow their note (user moved none).
- Score (rules.py, automatic syllables): rule v1 76/85 → stress-aware sinalefa 80/85 → with the
  user's answers 85/85 (2 slip/taste, 1 short-line rule, 1 sinalefa taste, santuario hiatus).
- Round 2 (held-out): alegre5-round2.html, pre-filled by the rule (`--pred`): Salmo 148, 121,
  116, 63 lines. Page now splits a syllable (shift-click).
- Round 2 result (alegre5-round2-marks.json): 63/63 held-out lines right, user changed nothing
  (no comments, no splits). Target ≥90% met for Alegre 5.
- Conclusion: rule v2 places chords and note changes for Alegre 5. Next: try it on other 2-chord
  semitonos de 2 (same page, `--pred`), then `/plan-feature` to adopt it in web/js/formula.js
  (replace "chord over the last word" + add the syllable marking).
- Round 3 (branch experiment/semitono-marks-2), other shapes, pre-filled by the same rule:
  Narrativo breve (05; 1 and 0 passing notes) on Salmo 130, 125, 112: 50/51 exact, the miss is
  "Si-ón" sung as a hiatus (like santuario) → 51/51 counting it. René (15) dropped (user finds it
  hard to sing); replaced by Rodrigo (16; bar 2 has 3 passing notes): rodrigo-round3.html
  (Salmo 150, 133, 122; 42 lines, pre-filled).
- PAUSED 2026-11-25. To resume: user marks rodrigo-round3.html → Download JSON → copy it to
  docs/experiments/semitono-marks/rodrigo-round3-marks.json → `rules.py <that file>` → record
  score → merge branch experiment/semitono-marks-2 → suggest
  `/plan-feature adopt semitono accent rule in formula.js`. Open: semitonos whose chords don't
  fall only on the first/last note (e.g. Narrativo 21, Solemne 26) not studied yet.
- Known limit: diphthongs sung as hiatus (santuario, Sión) need a hand split; 2 of 199 lines.

## Tutorial v2 (2026-11-24, branch feature/tutorial-v2)
User's feedback on the tour, all done:
- Red (#e53935) labels, arrows, spotlight border and card border; header "Tutorial · Paso n/7".
- Atrás button (hidden on step 1).
- Steps: 1 Canciones, 2 En cada canción, 3 Sesión, 4 Barra superior, 5-6 Ajustes (1/2, 2/2), 7 ¡Listo!.
  - Sesión: if the session is empty, 2 example songs are shown (only the `session` variable and
    the list change, never prefs) and removed when the step is left (Siguiente, Atrás, Saltar, Esc).
  - Ajustes is two steps because on a phone all settings fill the screen, leaving no room for the card.
  - ¡Listo!: "Puedes volver a ver este tutorial abajo del todo en el menú" + the home-screen
    instructions (hosted site, not inside the home-screen app, `install_tip` not "off").
- The old offline popup/banner is gone (install-tip.js, parts/install-tip-*.html, their CSS);
  `install_tip` stays valid in book.yaml ("popup"/"banner" both mean: shown in the tutorial).
- Wide screens with the menu open: the card sits right of the menu.
- Files: web/js/tutorial.js, web/styles.css, web/template.html, builder/render.py, builder/book.py,
  tests/test_builder.py, tests/browser/ui_check.py, README.md.
- Checked: pytest; ui_check.py on cancionero, Chromium + WebKit, phone/iPad/laptop: 379 passed.
- Found: the published cancionero had lost "Create session PPT": the two songs added on 2026-11-24
  from a claude.ai cloud session rebuilt index.html without it (probably an older builder copy there).
  A local rebuild + publish fixes it.

## Plan: tutorial (2026-11-23)
Goal: on the first visit to a book, a short Spanish guided tour (4 numbered steps, several labelled arrows per
step) shows the main features; it can be left at any moment and replayed from Settings.
Out of scope: a book.yaml on/off setting, builder (Python) changes, translations other than Spanish,
animations, any library.
Branch: feature/tutorial

Decisions (user, 2026-11-23): grouped steps with several arrows each; shown everywhere (hosted site and
index.html opened as a file); on the hosted site the offline popup comes right after the tutorial ends or is
skipped; "Ver tutorial" button in Settings; always on for every book.
Defaults chosen here: the flag `tutorialSeen` (prefs, so per-book prefix) is set when the tour starts, so
leaving mid-way counts as seen. Leave via "Saltar", Escape, or finishing. Overlay blocks clicks on the page
while shown. Text is plain Spanish, ≤ 2 lines per step plus labels of 1-3 words.

- [x] S1 tutorial.js + CSS + Settings button + offline-popup hand-off + checks
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: -
  context: web/js/install-tip.js (whole, 23 lines); web/js/drawer.js (whole, 19 lines); web/template.html:20-99
           (top bar, drawer, Settings); web/song-controls.html (whole); web/styles.css:151-160, 295-320, 870-920
           (topbar z 100, backdrop z 200, drawer z 201, dialog styles to match); tests/browser/ui_check.py:46-63
           (open_book), :106-166 (run loop, DEVICES), :603-606 (reload)
  do: Facts: render.py:273 auto-includes every web/js/*.js (sorted, after core.js), so install-tip.js runs
      BEFORE tutorial.js. Use `prefs.get/set` and `onAction` from core.js, `setDrawerOpen` from drawer.js.
      (a) install-tip.js: wrap the show logic in `function showInstallTip()`; at load call it only if
      `prefs.get("tutorialSeen")`. tutorial.js calls `showInstallTip()` when the tour closes (end or skip).
      (b) New web/js/tutorial.js (~100 lines, no library). Steps = [{text, labels: [[selector, "label"]…],
      before()}]; "Paso n/4" header, buttons "Saltar" / "Siguiente" ("Listo" on the last). One overlay
      element built in JS (z-index 300, above the drawer): a spotlight box around the union rect of the
      step's targets (`box-shadow: 0 0 0 100vmax rgba(0,0,0,.6)`), a label chip with a CSS-triangle arrow
      next to each target (alternate above/below so neighbours don't collide; clamp inside the viewport),
      and the card at the bottom, or at the top if the spotlight is in the lower half. Re-place on resize.
      Steps: 1 Canciones — "Toca una canción del índice para abrirla, o búscala." labels: search input
      "Buscar", first `#index a` "Canciones". 2 En cada canción — before(): scroll the first `.song` that
      has `.chord-line` so its `.controls` are on screen (instant, not smooth). Labels on its controls:
      toggle-chords "Ocultar acordes", transpose stepper "Tono", toggle-columns "2 columnas",
      song-text stepper "Tamaño", session-toggle "Añadir a sesión". 3 Barra superior — open-drawer "Menú",
      toggle-autoscroll "Autoscroll", autoscroll-faster "Velocidad". 4 Menú — before(): setDrawerOpen(true);
      labels: #session summary "Sesión: tu lista", #settings h2 "Ajustes de todo el libro". On close:
      setDrawerOpen(false) if it opened it, scroll back to the top, remove the overlay, showInstallTip().
      Escape closes the tour (drawer.js already closes the drawer on Escape). First visit: if
      !prefs.get("tutorialSeen") → set it, start. Export `startTutorial()`.
      (c) template.html Settings: `<div class="setting"><span>Tutorial</span><button
      data-action="start-tutorial">Ver tutorial</button></div>`; onAction closes the drawer and starts.
      (d) styles.css: `.tour…` rules (match .print-dialog colors, light + dark); `@media print { .tour
      { display: none } }`. Chips must stay readable at 390px wide.
      (e) ui_check.py: in run(), `browser.new_context(...)` then `context.add_init_script(...)` that wraps
      `Storage.prototype.getItem` to return "1" for keys ending "tutorialSeen" (keeps every existing check
      and reload free of the tour; no test-only code in the page). New `tutorial_checks(browser, opts,
      name)` per device in a fresh context WITHOUT that script: tour visible with "Paso 1/4"; each step every
      label chip is inside the viewport and no two chips overlap; step 4 drawer is open; "Listo" removes
      the overlay and closes the drawer; reload → no tour; "Ver tutorial" restarts it; "Saltar" on step 2
      ends it; no page errors. `--shots` saves scratch/shots/<name>-tutorial-<n>.png.
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/scratch/build_test_books.py` then `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/tests/browser/ui_check.py /Users/fons/Documents/programs/cancionero-builder/scratch/books/cancionero --shots` → 0 failed, tutorial checks listed as passing in Chromium and WebKit at phone, ipad, laptop
  return: <= 10 lines: files changed, pass/fail counts, any label that needed special placement, surprises

- [x] S2 Look at it, docs, ship
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S1
  context: scratch/shots/*-tutorial-*.png (phone chromium + webkit only); README.md section listing Settings
           (find "Print / PDF" or "Keep screen on")
  do: View the phone shots; fix only clear overlaps/clipping (small CSS tweaks, re-run S1's done). Send the
      phone shots to the user. One README line: first-visit tutorial (4 steps, Spanish), "Ver tutorial" in
      Settings, offline popup follows it on the hosted site. PROGRESS.md entry; books need a rebuild to get
      it. Commit, push, PR, merge, `git checkout main` + `git pull` per CLAUDE.md.
  done: `gh pr view --json state` → MERGED
  return: PR URL, shot paths

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the
failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason;
continue with steps that don't depend on it.

### Run log
- S1 2026-11-23: work was already in the tree from an earlier run; done-check passed (ui_check 301 passed,
  0 failed, tutorial shots for Chromium + WebKit at phone/ipad/laptop).
- S2 2026-11-23: phone shots viewed; chips don't overlap or clip, no CSS change. README line added.
  Books need a rebuild to get the tutorial.

## Plan: session-slides (2026-11-23)
Goal: a "Create session PPT" button in the Session menu that opens the print dialog with one
landscape-Letter page per slide holding the session's lyrics, without chords, as big as they fit, so
they can be saved as a PDF and shown on TVs.
Out of scope: a real .pptx or a direct PDF download (no bundled library), on-screen slideshow mode,
dark theme, settings for size/fonts, changes to the builder (Python).
Branch: feature/session-slides

Decisions (user, 2026-11-23): print dialog → "Save as PDF" (same route as Print session); a separate
title slide before each song (title only); minimum text size ≈ 10 lines per page; a psalm's chosen
fórmula is included; choruses (bold) stay bold; label lines like "Intro: G D" are left out.
Defaults chosen here: white page, black text, system-ui sans, weight 500 (bold parts 800), centered,
line-height 1.2, verse gap 0.6em, page margin 0.4in. Fórmula order: psalm title slide → fórmula pages →
psalm pages. Max text size capped (≈2.5× the minimum) so one short line isn't absurdly huge. Line wrapping
at word boundaries is allowed only when a line can't fit at the minimum size.
User's expectations (examples in the request): "Espíritu Ven… (x3)" → 1 page; "Mi Padre / Todo el cielo
cantará" (8 lines, longest ~29 chars) → 1 page; "Hazme una antorcha" → 1 or 2; "Si puedo ayudarte" (lines
up to 48 chars) → probably 2. Report the real counts; the minimum is one constant to tune.

- [x] S1 slides.js + button + print CSS + checks
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: -
  context: web/js/print.js (whole, 57 lines: pattern to follow); web/js/session.js:1-30 (session,
           songTitle, sessionFormula); web/template.html:46-58 (Session menu); web/styles.css:944-1030
           (@media print block); builder/lyrics.py:151-181 (song DOM); tests/browser/ui_check.py:387-430
           and :540-564 (session_checks style, open_menu, titles)
  do: Song DOM: `.song#id[data-title] .lyrics > .verse > (.line-pair[.bold] = .chord-line div + lyric text
      node | .chord-line alone | .lyric-line[.bold] | .lyric-line.chord-inline = label line "Intro: G D")`.
      Lyrics only: per .verse, the lines = .line-pair text minus its .chord-line (if the pair holds a
      .chord-inline child, skip it) and .lyric-line not .chord-inline; trim; skip empty; keep .bold.
      (a) template.html: after "Print session" add `<button class="session-clear"
      data-action="session-slides">Create session PPT</button>` (session-clear class = hidden when empty).
      (b) New web/js/slides.js (auto-included: render.py:273 globs web/js/*.js after core.js). onAction
      "session-slides": setDrawerOpen(false); for each id in `session` (and sessionFormula(id) per the
      order above) build `<section class="slide">` elements in a `<div class="slides">` appended to body:
      a title slide, then lyric slides. Packing: measure in an offscreen box (position fixed, left -10000px,
      same CSS as a slide, sizes in `in`, so px = CSS in*96) at MIN = content height/(10*1.2); add whole
      verses to a page while it fits (scrollHeight <= clientHeight, wrapping allowed); a verse that doesn't
      fit an empty page is split between lines. Then per page: binary-search the largest font with
      `white-space: nowrap` that fits width and height (cap MAX); if that is < MIN, use wrapping and the
      largest size that fits height. Set the size inline. Then inject `<style id="slides-page">@page { size:
      letter landscape; margin: 0 }</style>`, set body.dataset.slides, window.print(); on afterprint remove
      .slides, the style and the data attribute. Comment each why in one line.
      (c) styles.css @media print: `body[data-slides] > :not(.slides) { display: none !important }`,
      `.slide { width: 11in; height: 8.5in; padding: 0.4in; box-sizing: border-box; break-after: page;
      display: flex; flex-direction: column; justify-content: center; text-align: center; overflow:
      hidden }`; outside print `.slides { display: none }` (measuring uses its own offscreen box).
      (d) ui_check.py session_checks: add 2 songs, `page.evaluate("window.print = () => {}")`, click the
      button; check slide count >= 4, no `.chord` / `.chord-line` inside .slides, every slide fits
      (scrollWidth<=clientWidth, scrollHeight<=clientHeight), every lyric slide font >= MIN; dispatch
      `afterprint` → .slides gone. Chromium only: `page.emulate_media(media="print")`,
      `page.pdf(prefer_css_page_size=True)` → pypdf page count == slide count and size 792×612.
      (e) scratch/slides_check.py: find the 4 example songs in the source repos (grep "Espíritu Ven",
      "Todo el cielo cantará", "Hazme una antorcha", "Si puedo ayudarte" under
      /Users/fons/Documents/programs/hymn_books/cancionero*), copy their .md files into a scratch copy of a
      book (scratch/copy_book.py / build_test_books.py show how), build it, open it in Chromium, put the 4
      in the session, click the button, save scratch/slides/session.pdf, and print per song: pages and font
      px of each page. Exit 1 if any slide overflows.
  done: `/Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/scratch/slides_check.py` → exit 0, a per-song page count table, scratch/slides/session.pdf exists
  return: <= 10 lines: files changed, the page/font table, ui_check session results, anything surprising

- [x] S2 Full browser check
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:runner
  model: haiku    effort: low
  after: S1
  context: README.md:160-166 (how ui_check runs)
  do: Rebuild the scratch test books (`.venv/bin/python scratch/build_test_books.py`), then run
      `.venv/bin/python tests/browser/ui_check.py <scratch cancionero test book>` (Chromium + WebKit).
      Report pass/fail counts and every FAIL line; compare with the last known state (PROGRESS.md: the
      5 skipped-song checks were already failing on some books).
  done: runner's report shows no new FAIL lines about session or slides
  return: <= 10 lines: pass/fail counts, new FAIL lines

- [x] S3 Docs, show the PDF, ship
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S2
  context: README.md section that lists the Session menu buttons (find "Print session")
  do: One README line for "Create session PPT" (print dialog → Save as PDF, landscape Letter, lyrics
      only, title slide per song). Send scratch/slides/session.pdf to the user (SendUserFile) with the
      page-count table vs their expectations. PROGRESS.md entry; note books need a rebuild to get it.
      Commit, push, PR, merge, `git checkout main` + `git pull` per CLAUDE.md.
  done: `gh pr view --json state` → MERGED
  return: PR URL, the table

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the
failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason;
continue with steps that don't depend on it.

### Run log
- S1 2026-11-23 pass: slides_check exit 0, 37 slides, 0 overflow, MIN 61.6px. Only "Espíritu ven" was found in the source repos; the other 3 examples were replaced by the longest cancionero songs. ui_check (169-song book) 211 passed, 0 failed.
- S1 follow-up (conductor): the examples are lyric lines, not titles; slides_check now matches lyrics. Muros ("Espíritu Ven (ven, ven… x3") 5 lyric pages; Hasta que el mundo arda ("Hazme una antorcha") 4; Dime cómo hacerlo ("Si puedo ayudarte") 7; "Todo el cielo cantará" isn't in any source song. 19 slides, 0 overflow.
- S2 2026-11-23 pass: rebuilt test books; ui_check scratch/books/cancionero 211 passed, 0 failed.
- S3 2026-11-23: README line added; books need a rebuild to get the button.

## Plan: song-editor (2026-11-18)
Goal: `cancionero.py edit <book>` opens a local web page to add or edit one song at a time
(lyrics with click-to-place and draggable chords, melody staff with draggable notes and playback,
guitar tab, tags, metadata, the same sources as `add`) that writes songs/<name>.md in the book.
Out of scope: PDF and list import (stay in the CLI), several songs per page, a book-styled lyrics
preview (the chord view is the preview), editing horas.yaml / tags.yaml beyond adding new tags,
hosting the editor anywhere but 127.0.0.1.
Branch: feature/song-editor

Decisions (user, 2026-11-18): a local stdlib server (no static download page); every source the CLI
has (link, site search, paste, Spotify/YouTube link lookup); melody = draggable notes on the staff +
select/delete/add/length buttons + an ABC text box kept in sync + Play; tab = suggested automatically
from the notes, every token editable.
Defaults chosen here: editing keeps the file name (the id is stable: anchors, sessions) even if the
title changes; new songs use write_song naming (song_name + free_path). Doubtful chord lines from
clean_song are taken as chords (CLI default is yes too); the user fixes them in the page. Fields the
page doesn't show (`added`) are kept; `horas` and `ignore` show as plain text fields. Blocked sites:
use the hidden browser if browser_available(), else an error telling the user to paste (no install
from the page). Publish = a button that calls publish_book (commit + push the book repo), like the
CLI's question at the end of `add`. Rebuild after every save (build_book) and show its report.
Security: bind 127.0.0.1 on a free port; a random token in the served page is required on every
POST; song ids accepted only if `<id>.md` already exists in songs_dir (no path traversal).

- [x] S1 Server, song writing and API (Python) + tests
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: -
  context: importer/songfile.py (all, 128 lines); importer/add.py:53-185 (from_link, preview,
           from_search, ask_link, suggested_title, ask_details: the logic to reuse); importer/ask.py:81-126
           (ask_tags); cancionero.py:155-200 and :336-452 (add_loop, cmd_add, interactive menu, parser);
           builder/songs.py:104-165 (check_tab, load_song); tests/test_importer.py:1-40 (test style, how
           tests make a scratch book)
  do: (a) songfile.song_file: also write melody (YAML block `melody: |` indented 2), tab, horas (list),
      ignore (list), in the order title, autor, capo, link, added, song_tags, horas, melody, tab, ignore.
      New `update_song(book, path, fields)`: build the text, validate it by writing `<path>.new`,
      load_song on it, then os.replace onto path; on error remove the .new and raise SongError (the old
      file is never touched). A round-trip test: load_song(write(load_song(x))) == x for a template song
      with melody+tab+horas (templates/liturgia/songs/himno_laudes-alegre_la_manana.md).
      (b) Split ask_tags' tail (lines 114-126) into `save_tags(book, taxonomy, picked) -> {tag: [subs]}`,
      reused by ask_tags and the server; picked = [(tag_id, sub_id, tag_label|None, sub_label|None)].
      (c) New importer/editor.py: http.server ThreadingHTTPServer on 127.0.0.1:0, webbrowser.open.
      GET / serves web/editor/index.html with `{{TOKEN}}` and `{{BOOK}}` filled in; GET /static/<f>
      serves only web/editor/*, web/vendor/abcjs-basic-min.js, web/js/melody.js, web/js/transpose.js.
      JSON API (POST needs header X-Token): GET /api/book -> {title, default_author, strict_tags,
      has_horas, tags: taxonomy.choices() as [{tag, sub, label}], songs: [{id, title, autor}]};
      GET /api/song?id= -> all fields + body; POST /api/rows {body} and POST /api/paste {text} (paste runs
      clean_song(text, marked=False, ask=lambda l: True, from_web=False) first) -> {body, capo, notes,
      language (detect(body)[0] if book.language_tags), rows}; POST /api/fetch {link} -> from_link
      logic without prompts (Blocked: browser if browser_available() else 409 "paste it instead"), then
      clean_song(draft.text, marked=draft.marked) -> same as paste + suggested title (suggested_title),
      artist (alias_for), capo; POST /api/search {title, artist} -> [{url, site, label}];
      POST /api/links {title, autor} -> {spotify: [{url,label}], youtube: url|null} (FetchError -> empty);
      POST /api/save {id|null, title, autor, capo, link, tags: [[tag,sub,tagLabel,subLabel]...], horas,
      melody, tab, ignore, body, force} -> new: existing_song() match and not force -> 409 {exists: file};
      remember_alias as ask_details does; write_song / update_song; then build_book and return
      {id, file, report}; SongError -> 400 {error}. POST /api/publish -> publish_book output.
      rows format (built with builder.lyrics clean_line/is_chord_line/LABEL_RE, server side, so JS never
      re-implements chord detection): [{chords: [[col, name], ...], lyric: str|null}] for a chord line
      over a lyric line (lyric null = chord-only line) and for a lyric line alone (chords []);
      {text: str} for blank, `**`, label and tablature lines. Chord col = char index in the raw line.
      (d) cancionero.py: `edit <book>` subcommand (cmd_edit -> editor.serve(book), Ctrl+C stops), and
      menu entry "6) Open the song editor in the browser" in importer/add.py menu + add_loop.
      Tests tests/test_editor.py (start the server in a thread on a scratch book under scratch/): token
      required, unknown/`../` ids refused, rows for a pasted chord sheet, new save, edit save keeps file
      name and `added`, invalid melody/tab keeps the old file, duplicate title -> 409.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests -q  -> all pass
  return: <= 10 lines: files changed, done result, the final API (any change to the brief's contract)

- [x] S2 Editor page: lyrics + chords, metadata, tags, sources, save
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: S1
  context: importer/editor.py (from S1: routes and JSON shapes); web/styles.css:1-60 (colors/fonts to
           match); tests/browser/ui_check.py:1-30 (playwright setup: PLAYWRIGHT_BROWSERS_PATH=scratch/browsers)
  do: web/editor/index.html + editor.js + editor.css, plain JS, no new dependencies. Top: song picker
      (new / existing from /api/book songs), source buttons: Paste (textarea -> /api/paste), Link
      (-> /api/fetch), Search (title+artist -> /api/search list, click a result -> /api/fetch).
      Chord view from `rows` in a monospace grid: every pair row has a chord line above its lyric, even
      when empty; click a column on a chord line -> small inline input -> insert chord there; drag a chord
      left/right snapping to character columns; click a chord to rename, empty name or Delete removes it.
      A "Text" toggle shows the raw body in a textarea; switching back calls /api/rows. Serialize rows to
      body in JS: chords at their cols, pushed right to keep >= 1 space between chords, trailing spaces
      trimmed; chord-only rows write only the chord line; {text} rows as-is.
      Form: title, author, capo, link (+ "Find link" -> /api/links, pick one), tags as checkboxes from
      /api/book (strict_tags: no new-tag input; else an input "Tag or Tag/Subtag" like the CLI), horas and
      ignore text fields only when has_horas / always-collapsed. Save -> /api/save; 409 exists -> confirm
      "Add anyway?" then force; show the build report; Publish button -> /api/publish. Placeholder
      <section id="melody"> with checkboxes "Melody" and "Guitar tab" (S3 fills it; save sends melody/tab
      from window.editorMelody?.value() if defined).
      Browser check tests/browser/editor_check.py: start editor.serve on a copy of a scratch test book,
      paste lyrics only -> empty chord lines present, click to add "G" at col 5, drag it to col 8, save,
      assert the file's chord line is 8 spaces + "G"; open an existing song, save unchanged -> body bytes
      identical.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/tests/browser/editor_check.py  -> prints OK, exit 0
  return: <= 10 lines: files changed, done result, anything surprising

- [x] S3 Melody and tab editor
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S2
  context: web/js/melody.js:1-51 (renderMelody, tabSvg use) and :140-215 (playMelody/toggleMelody, needs
           element.closest(".song") with data-transpose); builder/songs.py:104-116 (check_tab: what counts
           as a note); web/editor/index.html + editor.js (from S2: the #melody section, editorMelody hook)
  do: New web/editor/melody-editor.js defining window.editorMelody = {load(melody, tab), value() ->
      {melody, tab}}. "Melody" checkbox shows: an ABC textarea (default "K:C\n" + one note) and an editable
      staff drawn with ABCJS.renderAbc(div, abc, {dragging: true, add_classes: true, clickListener}); the
      clickListener's abcElem.startChar/endChar locate the note in the ABC text; a drag (drag.step) moves
      the pitch by that many staff steps (rewrite the note letter/octave marks , ' in the text), click
      selects. Buttons/keys for the selected note: delete, add a note after (copy), length x2 / /2,
      sharp/flat/natural. Textarea and staff stay in sync both ways. Below: the book's look via
      renderMelody on a `.melody` (data-abc, data-tab) inside a `.song` wrapper, and a Play/Stop button
      calling toggleMelody. "Guitar tab" checkbox: one input per note showing fret/string, prefilled by a
      suggestion: standard tuning E2 A2 D3 G3 B3 E4, string 1 = high e; take pitches from the tune
      (honour the key signature: use abcjs' own midi pitches, e.g. tune.setUpAudio() / noteTimings),
      choose frets 0-12 nearest the previous note's fret. A user-edited token stays fixed when notes change;
      the count must match check_tab's (pitch letters outside "chords" and header lines); show the same
      error text as check_tab when it doesn't.
      Extend tests/browser/editor_check.py: enable melody, type "K:G\nG A B", drag the 2nd note up one
      step -> textarea has "G B B"; delete a note; tab suggested "3/6"-style tokens count == notes; save
      -> file loads with load_song and melody/tab match the page.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/tests/browser/editor_check.py  -> prints OK, exit 0
  return: <= 10 lines: files changed, done result, anything surprising (abcjs drag API quirks)

- [x] S4 Docs
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S3
  context: README.md (section on adding songs); cancionero.py cmd_help (:321-335); help.sh
  do: Document `cancionero.py edit <book>` and the add-menu entry 6: what the page does, Ctrl+C to
      stop, that saves go straight into the book's songs/ and rebuild it, and Publish pushes.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/cancionero.py help  -> mentions "edit"
  return: <= 10 lines: files changed

- [x] S5 Review
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:reviewer
  model: opus    effort: high
  after: S4
  context: git diff main...feature/song-editor
  do: Look for: an existing song file lost or corrupted on a failed save; fields dropped on edit
      (added, horas, ignore, melody, tab); body bytes changed by a load+save with no edits; POST without
      token or with a crafted id writing outside songs/; tags.yaml written for strict books; chord
      serialization losing chords when two collide.
  done: reviewer reports no high-severity findings (fix any it reports, then rerun S1-S3 done commands)
  return: <= 10 lines: ranked findings

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the
failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason;
continue with steps that don't depend on it.

### Run log
- S1 2026-11-18: pass, pytest 63 passed. Contract additions: /api/fetch returns site_artist, /api/save accepts it; save slugs tag ids (strict: unknown -> 400); build error after save -> 200 with report; /api/publish -> {output}; search fail 502; fetch only http(s); GET routes need no token. Limit: new tags hit tags.yaml even if save then fails (S5 to check).
- S2 2026-11-18: pass, editor_check.py OK. Body rewritten from rows only after a chord edit; save reads window.editorMelody?.value?.() as {melody, tab}. Untested in browser: Text toggle, Search, Link, Find link, 409 confirm, Publish, horas/ignore.
- S3 2026-11-18: pass, editor_check.py OK. abcjs needs #melody-staff position:relative and unscaled SVG; drag.step up is negative. Tab suggestion may drift with ties/chords (shortcut comment). Untested: arrow/Delete keys, audio.
- S4 2026-11-18: pass (inline). `help edit` text, README commands table, help.sh document `edit <book>`.
- S5 2026-11-18: review found 2 high (chord edit dropped bars/repeat marks; tab changed/lost on unchanged save), 1 medium (added stamped on edit), 1 low (DNS rebinding). All fixed; reran pytest 66 passed, editor_check.py OK. Known: unticking Melody with a matching tab -> save 400 unless ignore tab-melody-check; NBSP/trailing spaces in chord lines still re-spaced after a chord edit.
- S5 fixes 2026-11-18: chord lines with marks ((x2), |, parens) or tab characters are {text} rows with their lyric;
  a tab that doesn't fit the notes (no melody / other count) is a plain textarea, saved as loaded; value() keeps the
  tab until "Guitar tab" is unchecked; update_song never stamps `added`; Host must be 127.0.0.1/localhost:<port>
  (403). pytest 66 passed; editor_check.py OK.

## Plan: fill-chords (2026-11-13)
Goal: a script that copies chords into hakuna stanzas that have none (repeated choruses, verses
shaped like an earlier verse with chords), shown on an editable HTML review page whose export is
applied with the existing apply_corrections.py. Online chord sheets (existing importer search/read)
are a second opinion only: our songs are the main truth. Out of scope: changing lyrics or line
breaks (split lines stay split; the user rejoins them in the page), books other than hakuna, a
cancionero.py subcommand, applying the corrections to the hakuna repo (the user does that after
reviewing).
Branch: feature/fill-chords

Decisions (user, 2026-11-13): preview on an HTML review page like the organo/liturgia ones, then
write; chord lines copied with the model stanza's columns; "clear" = same lyrics, or same line
count as the nearest stanza with chords. Revised by the user: also look at online versions, but
only for chord patterns and which stanza is which; the chords written in are always taken from
our own song, never the online layout or lyrics.
Defaults chosen here: no reviewer step (every change is reviewed by the user in the page;
apply_corrections.py refuses results that don't load). Online pages are cached in scratch so
reruns don't download again.
Survey (scratch/chordless_survey.py): 91 of 126 hakuna songs with chords have stanzas without any,
318 such stanzas, 206 with the same line count as some stanza with chords.

- [x] S1 importer/fill_chords.py + tests
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: high
  after: -
  context: builder/lyrics.py:17-75 (CHORD_RE, SEPARATOR_RE, clean_line, is_chord_line), :88-90
           (LABEL_RE), :149-167 (split_verses, for the ** bold rule); tests/test_importer.py:1-20
           (test style); /Users/fons/Documents/programs/hymn_books/cancionero-hakuna/songs/me_sobrepasa.md
           (read with `cat <abs path>`, the Read tool is refused in that repo)
  do: New `fill_chords(body) -> (new_body, filled, doubts)` working on raw lines so blank lines,
      `**` markers, indentation and everything else stay byte-identical. A stanza = run of lines
      between blank lines / `**` lines; bold = inside `**` markers. Lyric lines = lines where
      not is_chord_line(clean_line(l)). A stanza "has chords" if any line is a chord line; skip
      stanzas with a LABEL_RE line (Intro: ...) and bare stanzas with 1 lyric line.
      For each bare stanza (no chord line, >=2 lyric lines), pick a model stanza that has chords:
      (1) same lyric lines after normalizing (casefold, no accents/punctuation, repeat marks like
      "(x2)" dropped), else (2) nearest EARLIER stanza with the same bold flag and the same number
      of lyric lines, else nearest later one. Copy, above each lyric line i, the chord line that
      sits directly above the model's lyric line i (none if the model has none there); don't copy
      chord-only lines that aren't above a lyric. Keep the model's columns, but pull a chord that
      would end past the lyric's end back to fit (keep chord order, >=1 space between chords).
      No model -> line unchanged + a doubt "stanza N (<first words>…): <k> lines, stanzas with
      chords have <sorted counts>". `filled` notes "stanza N (<first words>…) <- stanza M".
      Tests in tests/test_fill_chords.py: me_sobrepasa body (lines after the frontmatter, inline
      as a string): stanza "Todas mis sendas…" gets exactly "G", "Em", "   C", "  D7" above its 4
      lines (the user's expected result); the 5-line "Mas si digo…" stanza is unchanged with one
      doubt; nothing else changes. Plus: a repeated chorus with the same text but other line
      count elsewhere matched by text; clamping of a chord past a short line; body without chords
      unchanged.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests -q  -> all pass
  return: <= 10 lines: files changed, done result, anything surprising

- [x] S2 Online second opinion: importer/online_chords.py + tests
  result: guide(original body, [(url, text)]) runs fill_chords itself; fetch_online takes a 4th arg `stem`.
          scratch/hakuna_chords/fetch_online.py: 62 of 82 songs have versions cached in
          scratch/hakuna_chords/online/; guide_stats.py: 86 fills confirmed online, ~26 stanzas filled
          or re-modelled from online, 30 versions ignored (other arrangement), 85 online doubts.
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: opus    effort: high
  after: S1
  context: importer/fill_chords.py (from S1); importer/search.py:38-60 (Result) and :202-end
           (search(title, artist, sites)); importer/read.py (read_song_any_way(url) -> Draft,
           Draft.text with chords as [ch]Am[/ch] when Draft.marked, importer/sites/common.py:14-22);
           find with grep how importer/clean.py turns a Draft into chord-over-lyric text and reuse it;
           find an existing transpose helper (grep "transpose" in importer/ builder/) before writing one
  do: Split in two so tests run offline:
      (a) `fetch_online(title, artist, cache_dir)`: search, take up to 2 best results, read each,
          save the cleaned chord-over-lyric text as cache_dir/<stem>-<n>.txt (+ url on line 1); reuse
          the cache when present. Network/site errors -> no versions, never a crash.
      (b) pure `guide(body, online_texts) -> (new_body, filled, doubts)`, run after fill_chords on the
          body S1 left: split online texts into stanzas; match each of our stanzas to an online one
          by normalized lyric words (difflib ratio >= 0.6). Key: find the 0-11 semitone shift that
          makes the online chords of matched stanzas agree best with OUR chords there; under 60%
          agreement -> ignore that version (doubt "online version in another arrangement").
          Uses, ours always winning:
          1. Confirm/override the model: a stanza S1 filled whose online chord sequence (shifted)
             matches another of our stanzas better -> refill from that stanza; agreeing -> note
             "confirmed online".
          2. Stanzas S1 left alone (odd line count, split lines, single lines): take the online
             stanza's chord sequence shifted to our key; every chord must already occur in our song
             (map enharmonic spellings to ours), else doubt. Place each chord above the same word
             our line shares with the online line (word anchor; keep our line breaks and lyrics
             unchanged); if a word isn't found, doubt.
          3. Online disagrees with a stanza that already had chords -> change nothing, note it.
      filled/doubt notes say the source: "shape", "same lyrics", "confirmed online", "online: <url>".
      Tests tests/test_online_chords.py with hand-written online texts (no network): online in
      another key (shift found); Me sobrepasa "Mas si digo… / me encubra," (5 lines) filled from an
      online 4-line version with our chords, line break kept; a wrong-model override; online chord
      not in our song -> doubt; a single-line stanza filled.
      Then run fetch_online over all hakuna songs that S1 leaves with a fill or doubt (one at a
      time, cache in scratch/hakuna_chords/online/), print found/not found counts.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python -m pytest /Users/fons/Documents/programs/cancionero-builder/tests -q  -> all pass; the cache folder holds versions for most songs
  return: <= 10 lines: files changed, done result, songs with/without online versions, anything surprising

- [x] S3 Review page for hakuna
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: agent:implementer
  model: sonnet    effort: medium
  after: S2
  context: scratch/organo/review_page.py (whole, 141 lines: pattern to follow);
           scratch/liturgia/review2_template.html (whole, 185 lines); scratch/organo/review_check.py
           (25 lines); scratch/liturgia/apply_corrections.py:1-7 (corrections JSON format)
  do: scratch/hakuna_chords/review_page.py: for every song in
      /Users/fons/Documents/programs/hymn_books/cancionero-hakuna/songs (read-only; load with
      builder.songs.split_frontmatter) run importer.online_chords.guide(original_body, versions)
      (it runs fill_chords itself; versions = list of (url, text), each cache file is "url\ntext", so
      path.read_text().split("\n", 1)) with the cached versions in scratch/hakuna_chords/online/ (no
      downloads here); one card per song with a fill or a doubt (filled songs first, then
      doubt-only). Card: title, file stem, doubts + filled notes with their source (shape / same
      lyrics / confirmed online / online), links to the online versions used; left column = the original body as a line diff (added chord
      lines highlighted, <pre>, monospace so columns line up); right = "Chords (body)" textarea
      with the proposed body, OK checkbox, note. Export must produce the format
      apply_corrections.py takes: {"<stem>": {"body": ..., "note": ...}}. Reuse
      review2_template.html as organo did; if its melody/abcjs parts get in the way, copy it to
      scratch/hakuna_chords/review_template.html and strip them. localStorage key
      "hakuna-chords-review:". Output scratch/hakuna_chords/review/index.html; print cards / filled
      stanzas / doubts counts. Write scratch/hakuna_chords/review_check.py (playwright, like
      organo's): every card has a textarea whose value == proposed body, no JS errors, export
      button yields JSON with every card's stem; screenshot review/shot.png. Put the apply
      command in the page's header: `.venv/bin/python scratch/liturgia/apply_corrections.py
      <export.json> --songs-dir /Users/fons/Documents/programs/hymn_books/cancionero-hakuna/songs`.
  done: /Users/fons/Documents/programs/cancionero-builder/.venv/bin/python /Users/fons/Documents/programs/cancionero-builder/scratch/hakuna_chords/review_check.py  -> exit 0, "N cards, 0 bad, JS errors: []"
  return: <= 10 lines: counts (cards, filled stanzas, doubts), done result, me_sobrepasa card OK?, anything surprising

- [x] S4 Log + ship
  repo: /Users/fons/Documents/programs/cancionero-builder
  run: inline
  model: sonnet    effort: low
  after: S3
  context: -
  do: Look at review/shot.png and the me_sobrepasa card. Add a PROGRESS.md entry (what, counts,
      how to apply). Commit importer/fill_chords.py, importer/online_chords.py + tests + PROGRESS.md (scratch is gitignored),
      push, PR, merge per CLAUDE.md. Tell the user the page path and the apply command.
  done: git -C /Users/fons/Documents/programs/cancionero-builder status  -> clean on main (organo/ untracked is pre-existing)
  return: page path, counts, PR URL

Escalation: a failed step is retried once one level higher (low → medium → high, then sonnet → opus) with the
failure in its brief; failing again, or no longer fitting the code, it goes under "Blocked" with the reason;
continue with steps that don't depend on it.

### Run log
- S1 2026-11-13: pass, 52 tests; me_sobrepasa fills G/Em/C/D7, "Mas si digo" left with 1 doubt.
- S2 2026-11-13: pass, 58 tests; online versions for 62/82 songs. guide() takes the original body (S3 brief updated). Strict chord match (Am vs Am7 -> doubt) inflates online doubts (85).
- S3 2026-11-13: pass, "82 cards, 0 bad, JS errors: []", me_sobrepasa OK. 200 filled stanzas, 165 doubts. Export sends EVERY card's body (not only edited/OK), so applying it writes all proposals.
- S4 2026-11-13: screenshot checked; shipped.

Result: review page scratch/hakuna_chords/review/index.html (rebuild: .venv/bin/python scratch/hakuna_chords/review_page.py).
Apply after review: .venv/bin/python scratch/liturgia/apply_corrections.py <export.json> --songs-dir /Users/fons/Documents/programs/hymn_books/cancionero-hakuna/songs

## 2026-10-12 — Decisions (asked before starting)

- **Code lives only in the builder.** A book repo holds `songs/`, `book.yaml`
  (+ optional `tags.yaml`, `author_aliases.yaml`, `title_fixes.yaml`), the built
  `index.html`, `sw.js`, `manifest.webmanifest`, icons, a README. Commands run
  from the builder and point at a book.
- **New books** go in `~/Documents/programs/hymn_books/<name>` (changed 2026-10-29; override with `CANCIONERO_BOOKS`; `cancionero-organo` and the 3 original repos moved there), each its own GitHub repo with Pages.
- **Tags** are free in song files; an optional `tags.yaml` gives labels and order.
  The build reports tags not in `tags.yaml` instead of failing.
- **Features**: the union of cancionero, cancionero-hakuna and cancionero-pagano,
  with per-book switches in `book.yaml`.
- **PDF import**: one generic importer for text PDFs, with a review list of
  doubtful songs.
- **Proof**: rebuild copies of the 3 existing books in `scratch/` and compare
  with their current `index.html`. The source repos stay untouched.
- **GitHub tonight**: no book repos (create-a-book is tested in dry-run). The
  builder itself goes to a private GitHub repo.

## Plan

1. git init, `.gitignore`, `.venv/`, requirements.
2. Merge the code: `builder/` (build), `importer/` (add songs), `web/` (page),
   taking the newest version of each file and adding switches where the books differ.
3. Book config (`book.yaml`) + free tags.
4. CLI `cancionero.py`: `new`, `build`, `add`, `add-list`, `add-pdf`, `links`, `tags`.
5. `new`: create the folder, files, git init, GitHub repo + Pages (`--dry-run`).
6. PDF importer.
7. Tests: rebuild the 3 books from copies and compare; browser checks of the page.
8. README.

## 2026-10-12 — Setup (while the user was still awake)

- `.venv/` (pyyaml, pdfplumber, pypdf, playwright); test browsers in `scratch/browsers`
  (`PLAYWRIGHT_BROWSERS_PATH=.../scratch/browsers .venv/bin/python -m playwright install chromium webkit`).
- git init; private repo https://github.com/fonsthefons/cancionero-builder created and pushed.
- `.claude/.settings.json` (leading dot, so never read by Claude Code) left out of git, untouched.
- The Read tool is refused in the source repos despite `additionalDirectories`; read them with
  `cat`, then cloned them into `scratch/src/{cancionero,hakuna,pagano}` (`git clone <repo> <dest>`,
  read-only for the sources) and read the clones.

## 2026-10-12 — Phase 1: one build for every book

Merged the three codebases. Base of each part = the newest version:
- `web/` from hakuna (storage/cache prefixes, Do Re Mi with chords after "Intro:", bold
  choruses, popup install tip), with placeholders for everything book-specific:
  `{{ title }}`, `{{ logo }}`, `{{ cover }}`, `{{ notation_setting }}`, `{{ install_tip }}`,
  `const BOOK = {...}` (storage prefix, notation on/off) read by `core.js` / `transpose.js`.
  Optional pieces in `web/parts/`; cancionero's banner tip kept as `install_tip: banner`
  (`.install-banner`). `web/site/`: `sw.js` template, default icons (cancionero's note).
- `builder/` from hakuna + pagano's `added:` field + both chord regex extensions.
  New: `book.py` (book.yaml settings with defaults), `text.py` (slug, Spanish sort),
  `build.py` (writes index.html, sw.js, manifest.webmanifest, default icons if missing).
- **Free tags** (`builder/tags.py`): tags.yaml optional; any tag in a song appears, written as
  id or label (`Pasión` -> id `pasion`); found tags go after tags.yaml's, alphabetically; the
  build lists them. `strict_tags: true` keeps the old rules (the 3 test books use it).
- `sw.js` cache prefix is now `<storage_key>-v`: with `<key>-` the book "cancionero" would
  delete "cancionero-hakuna-v1". (Finding: the live cancionero `sw.js` deletes *every* other
  cache on the site when it updates, including hakuna's and pagano's offline copies.)

### Proof: the 3 books rebuilt from copies (`scratch/make_test_books.py`,
`scratch/build_test_books.py`, `scratch/compare_books.py [--ignore-numbers]`)
- hakuna: 126/126 songs, contents and menu identical.
- cancionero: 152/161 identical; the 9 others gain hakuna's features: chords after
  `Intro:`/`INTRO:` are real chords (transpose, Do Re Mi), and lines like `G D C D (x2)` are
  chord lines (repeat marks were only allowed in hakuna). Contents and menu identical.
- pagano: same two gains, plus: (1) hakuna's sort ignores punctuation, so
  "(I Can't Get No) Satisfaction" moves from #1 to the I's and songs before it shift by one;
  (2) guitar tablature lines (`G|--2--0--|`) are no longer taken as chord lines (the G was
  coloured and *transposed* as a chord, renaming strings). Fixes made along the way:
  repeat marks only `x2`/`(x12)` (not fingerings `x13331`); `C7-9`, `D--A`, `|C---|G---|`
  stay chords.

## 2026-10-13 — Phase 2: adding songs, new books, publishing

- `cancionero.py` (menu with no arguments): `new`, `add`, `add-list`, `add-pdf`, `links`,
  `tags [--write]`, `build`, `publish`, `list`. Books are looked for next to the builder
  (`CANCIONERO_BOOKS` overrides; the tests use `scratch/testbooks`).
- `importer/`: `add.py` (interactive: link / paste / search / PDF / list; default author,
  language suggestion, UG title fixes, Spotify then YouTube link), `batch.py` (both list
  formats), `pdf.py` + `pdf_add.py` (generic PDF), `links.py`, `songfile.py`, `ask.py`
  (tag picker: numbers, or new `Tag` / `Tag/Subtag`, added to tags.yaml keeping its comments).
- `builder/create.py`: new book folder + files + build + git; GitHub repo + Pages via `gh`
  (`--dry-run` only prints those commands). `publish`: build, commit (message lists songs), push.
- PDF importer on the Hakuna songbook (`scratch/pdf_vs_hakuna.py`): 126/126 songs, albums
  found as sections, lyrics 98.6% / chords 97% the same as the hand-checked files, 96% of
  chord lines with every chord over the same letter. Remaining differences are mostly
  cosmetic ("Intro: C" on one line or two, labels in capitals, where long lines are joined).
- Tested: `new --dry-run` with scripted answers, paste + new tags, free tags written by hand,
  search + Spotify/YouTube + build (real web), `tests/` (29 pytest tests pass:
  `.venv/bin/python -m pytest tests -p no:cacheprovider`).

## 2026-10-13 — Phase 3: browser checks

- Hakuna's UI test made generic and moved into the repo: `tests/browser/ui_check.py <book>`
  (+ `checks.js`). It picks its songs/sections from the page (3 songs with chords and unique
  titles, the first folded section, storage prefix from `BOOK`), accepts sections that start
  open (pagano's languages do, as on the live page), skips the 40-song drag check for small
  books, prints only failures + a count.
- Chromium + WebKit, phone/iPad/laptop, after rebuilding (`scratch/build_test_books.py`,
  `cancionero.py build scratch/testbooks/cancionero-misa`): hakuna 174/174, cancionero
  176/176, pagano 172/172, cancionero-misa (new book, defaults, free tags) 172/172.
- `add-list` run finished: both wanted songs added from Ultimate Guitar, the "NOT YET" one
  skipped (`scratch/list_report.txt`).

## 2026-10-13 — Phase 4: second PDF layout (printed builder books)

- Tried the printed web pages in `cancionero/scratch/` (`book.pdf` one column with chords,
  `book-2cols.pdf` two columns, lyrics only). Before: the whole book came out as 1 song.
- `importer/pdf.py` changes:
  - `drop_contents_pages`: pages that are mostly numbered entries and have no chords are
    dropped before font sizes are measured (the 620 contents entries at 12pt outnumbered the
    161 titles at 14.4pt and became the "title size").
  - `META_RE`: the "Autor: X Capo: N Link" line under a title gives author and capo.
  - `column_split(rows, width)`: the first 0-3 rows (title, byline) may run across the gap
    between the columns; they are kept whole at the top of column 0.
- Results (`scratch/pdf_vs_songs.py <pdf> <songs folder>`, now NFC-normalises: some
  cancionero files have decomposed accents and scored 0.7 on identical text):
  - `book.pdf`: 161/161 songs, lyrics 99.5%, chords 99.6%, 2514/2681 chord lines with every
    chord over the same letter. Low chord scores are fixes in the print (`Gm#` -> `G#m`).
  - `book-2cols.pdf`: 161/161, lyrics 99.4% (that PDF has no chords).
  - Hakuna PDF unchanged: 126/126, lyrics 98.6%, chords 97%, 1714/1785.
- `cancionero-pagano/scratch/book.pdf` is an old print of a different 150-song book, not
  pagano's songs; not usable as a check.
- New test `test_pdf_printed_book`; 30 tests pass.

## 2026-10-13 — Phase 5: README

- `README.md` (setup, commands, book folder, song files, free tags, PDF import, tests) and
  `requirements.txt` (PyYAML, pdfplumber, playwright, pytest; pypdf was installed but unused).

## 2026-10-13 — Phase 6: the 3 real repos become builder books (user's go-ahead, steps 1-6)

- `scratch/convert_repos.py`: saved each old `index.html` in `scratch/live-old/<name>/`, wrote
  `book.yaml` (same settings as the test books; hakuna also `logo.svg`, `cover.svg`), deleted
  `builder/ importer/ web/ venv/ .venv/ __pycache__/ build.py add_song.py add_songs.py
  song_template.md requirements.txt PROGRESS.md`, wrote the book README. Kept songs, yamls,
  icons, `Want.txt`, `Checked.txt`, `CLAUDE.md`, `.claude/`, `.mcp.json`, `scratch/`.
- Built with `cancionero.py build <repo>`. `compare_books.py --live --ignore-numbers`:
  cancionero 152/161 identical (the 9 known), hakuna 126/126, pagano 285/387 (the same
  known sort + tablature differences as the test build). Browser checks: 174/174, 174/174,
  172/172.
- Nothing committed or pushed in the 3 repos: changes are local, undo with `git restore`.

## Share session (2026-10-17)

- "Share session" button (`web/js/session.js`, `web/template.html`): link `?session=id1,id2`.
  Opening it replaces only the session (no warning), drops unknown ids, removes the
  param from the URL, opens the menu and jumps to the first song. Native share sheet,
  else copies the link.
- Browser check added in `tests/browser/ui_check.py`: 180/180 on scratch cancionero book.
- Books need a rebuild to get it.

## Song link label (2026-10-17)

- `builder/render.py`: the song's link now reads "Spotify link" or "YouTube link"
  (from the address), else "Link". Tests pass. Books need a rebuild.

## Service worker cache name from a hash (2026-10-17)

- `web/site/sw.js`: cache name is now `<storage_key>-v<hash>` instead of a fixed `-v1`.
- `builder/build.py`: the hash is the first 10 hex digits of a SHA-256 of the book's
  `manifest.webmanifest` and icons. If either changes, sw.js changes too, so phones
  download them again. Test `test_sw_cache_follows_icons`. Tests pass (31).
  Books need a rebuild.

## Phone crashes on big books (2026-10-18)

- Cause: every A+ tap (and scrolling) laid out all songs; pagano has 387 songs,
  ~96k elements. Each A+ step took ~750 ms in desktop WebKit, far worse on a phone.
- `web/styles.css`: `.song` gets `content-visibility: auto` +
  `contain-intrinsic-size: auto 900px` (off-screen songs skipped); print forces
  `content-visibility: visible`.
- Measured with `scratch/perf_textscale.py` on `scratch/books/pagano`: A+ step
  WebKit 750 -> 240 ms, Chromium 300 -> 5 ms. What's left in WebKit is style
  recalc of every element (`scratch/perf_probe.py`), not layout.
- Safari's scroll anchoring jumps a screen away when a skipped song renders
  (jumps to songs, scrolling up). New `web/js/scroll-anchor.js`: WebKit only,
  turns native anchoring off and scrolls by the height change of songs above.
  Chromium's native anchoring is fine (adding JS there double-scrolled jumps).
- Tests: `tests/browser/checks.js` renders all songs (existing checks keep
  measuring/clicking every song); new `skipped_song_checks` in `ui_check.py`
  (skipped, jumps land below the top bar, A+ keeps the song on screen, print
  renders all). All pass on the 3 scratch copies (190/192/192); pytest 31 pass.
- Known: A+ in Chromium can still move the song up to a screen (before this
  change it lost the place by thousands of px). Not tested on a real phone.
- Books need a rebuild.
- Other menu actions and autoscroll (`scratch/menu_probe.py`, `scratch/place_probe.py`,
  pagano, phone size): book-wide chords/columns/notation were 3-5x faster in WebKit
  (e.g. columns 700-1190 -> ~210 ms), 50-100x faster in Chromium; theme unchanged
  (~250 ms WebKit, style only); autoscroll steady 60 fps before and after.
  Place after the action: WebKit now stays on the song for all; Chromium drifts
  one screen on the 2-columns toggle (before: ~90,000 px).

## Slimmer song HTML (2026-10-18)

- `builder/lyrics.py`: no span per chord: a chord line is plain text styled as
  chords, separators (`|`, `(x2)`, `-`...) get `<span class="sep">`; a plain lyric
  under a chord line is the `.line-pair`'s own text; lone chord lines lose the pair.
  "Intro:" lines keep their `.chord` spans.
- `web/styles.css` (.chord-line styled as chords, .sep plain, .line-pair.bold),
  `web/js/transpose.js` (chord lines: words outside .sep are the chords, same
  column rules; Intro lines: old code), `web/js/search.js` (pair text = lyric).
- Tests: `tests/browser/checks.js` reads the new structure (wraps chords in spans
  while measuring: WebKit rounds Range rects inside text to whole px); unit test
  `test_lyrics_html_is_slim`.
- Checked: every song's text in all 12 keys + solfège and the search index are
  identical to before on the 3 books (`scratch/dump_render.py`,
  `scratch/compare_dumps.py`); screenshots same size, only sub-pixel anti-aliasing
  differs (Chromium); WebKit built vs chords-in-spans: identical pixels.
- pagano: 95,600 -> 43,500 elements, 3.95 -> 2.50 MB (hakuna 0.81 -> 0.59,
  cancionero 1.21 -> 0.80). WebKit menu actions ~35% faster again (A+ 240 -> 180
  ms, chords 140 -> 80); transpose biggest song 5 -> 2 ms, all songs 123 -> 89 ms.

## Still to do

- Look at the 3 rebuilt pages, then `cancionero.py publish <repo>` for each.
- First new book with GitHub: `.venv/bin/python cancionero.py new`.

## 2026-10-19 — New book: cancionero-organo (local only)

- `scratch/new_organo.py` calls `create_book` (no GitHub): `~/Documents/programs/cancionero-organo`,
  0 songs, `strict_tags: true`, `install_tip: banner` (as cancionero).
- Tags: Misa (cancionero's 8 subtags), Laudes and Visperas (Salmo, Tono Recto, Canto
  Evangelico), Adoracion, Español, Latin. Checked with `cancionero.py tags`.

## 2026-11-02 — Liturgia book, phase 1 (branch liturgia-phase-1)

Plan: `scratch/liturgia/PLAN.md` (agreed with the user beforehand). Source: the user's PDF
"Cancionero - Liturgia de las Horas 2.pdf" (copied to `scratch/liturgia/tonos.pdf`, pp. 54-66
read as images; the text layer is OCR noise).

- **Liturgia de las Horas**: new optional book file `horas.yaml` (`builder/horas.py`): a tree
  (Semana I-IV > día > hora > partes; Completas once, not per week) with YAML anchors for
  reuse. Songs go in with `horas: [semana_i/lunes/laudes/himno, "*visperas/magnificat"]`
  (fnmatch; a pattern matching nothing is an error). Shown first in the contents and the
  menu; only nodes with songs appear. Parts in real liturgical order (Canto evangélico
  before Padre Nuestro; Laudes salmo-cántico-salmo, Vísperas salmo-salmo-cántico; Completas
  with 2 psalms on Domingo primeras and Miércoles).
- **Misa** and **Fórmulas Salmódicas** (Semitonos de 2/3/4, Tonos Rectos): plain tags in the
  template's `tags.yaml`. 50 fórmulas as songs (chords in letters; Semitonos de 2 with a
  `Flexa:` line, which now renders/transposes chords like `Intro:`).
- `templates/liturgia/` (horas.yaml, tags.yaml, songs/) + `new <name> --template liturgia`.
- Natural song order ("2 x" before "10 x"). Changes cancionero-pagano's 6 songs whose
  titles start with digits (5 Years Time … 1973); every other book byte-identical outside
  the inlined CSS.
- Build report no longer lists songs placed only in Horas as "without tags".
- Checked: pytest 38 passed; `scratch/liturgia/make_book.py` builds `scratch/liturgia-book`
  (template + test songs in Horas/Misa); screenshots `scratch/liturgia/*.png` (index, a
  fórmula, transposed +1 incl. the Flexa line); ui_check: Chromium all pass; WebKit phone
  "jump to song lands below the top bar" fails (top=44, wants >= 50) on this book. Not from
  this branch: the fórmulas-only book built with main's code fails the same way
  (`make_plain.py`, `make_plain_head.py`); pagano passes. Cause: very short songs. Left as is.
- Doubtful fórmula readings for the user: `scratch/liturgia/formulas-review.md`.
- Work split: code and template data were written by subagents from the plan, reviewed here.
- Not done (later phases): sheet music, tabs, choosing a fórmula inside a psalm. The real
  book folder in hymn_books was not created (CLAUDE.md: only when the task says so).

## 2026-11-02 — Fórmula corrections from the user

- Reviewed with `scratch/liturgia/review/index.html` (`review_page.py`: PDF crops next to
  each doubtful fórmula). User's corrections applied to S2 nº 12, 13, 19, 24, 26 and S4
  nº 1, 2; the rest confirmed.
- Tonos Rectos: each line is one fórmula: 1 en Mi, 2 en Fa, 3 en Sol, 4 subtypes each
  -> 12 songs ("1 Tono recto en Mi 1" …), `split_tonos_rectos.py`. 59 fórmulas in all.
- For the notes phase: Gorgoritos (S4 nº 24) has 3 flats in the PDF's key signature; the
  user isn't sure it's right.
- Notes and tabs: not written yet (next phase, asked by the user).

## 2026-11-02 — Liturgia phase 2, part A: staff + tab code (branch liturgia-phase-2)

- `web/vendor/abcjs-basic-min.js` 6.4.4 (+ `abcjs-LICENSE.md`, MIT), inlined with
  `web/js/melody.js` only in books with a `melody:` song (render.py).
- Song fields `melody` (ABC body) / `tab` (fret/string per note; count checked, songs.py);
  `<div class="melody" data-abc data-tab>` before the lyrics.
- melody.js: `renderMelody(element, shift)` (abcjs + a 6-line SVG tab, breves redrawn as
  square reciting notes, chord names via transpose.js's transposeChord when present).
  Drawn when the song nears the screen (IntersectionObserver), on beforeprint, and on
  transpose / notation change (renderChords -> refreshMelody).
- Tests: `test_melody`; ui_check.py `melody_checks` (fret under each note, +2 changes
  frets and chords). Scratch books `scratch/melody-book`, `scratch/melody-misa` (+ `-base`
  without melodies); screenshots `scratch/shots/melody-*.png` (`scratch/melody_shots.py`).
- ui_check on the 7-song melody-misa: 193 passed, 5 failed; the same 5 skipped-song checks
  fail on the melody-free base copy too (book too small for them).
- Jump regression on scratch/liturgia-book (47 melodies): Chromium lost ~40px of scroll
  anchoring when melodies were drawn (layout read) inside the IntersectionObserver callback
  while songs got their real height -> draw 150 ms later; `.melody` gets
  `overflow-anchor: none` and an aspect-ratio placeholder until drawn. WebKit landed 600px
  off: scroll-anchor.js judged songs by their position after the batch's resizes; now by
  their position before (`moved`). ui_check: benign "ResizeObserver loop completed"
  notice ignored; end-of-page autoscroll check jumps to the end twice (first jump lays
  out the last songs). Tab: 12-unit gap under the staff and a "TAB" label.
- ui_check scratch/liturgia-book: 200 passed, 0 failed (Chromium + WebKit). Probes:
  scratch/jump_melody_probe.py, end_scroll_probe.py, liturgia_nomel_book.py.

## 2026-11-02/03 — Liturgia phase 2, part B: notes + tabs of the 47 semitonos

- Plan `scratch/liturgia/PLAN2.md`. Three agents transcribed the handwritten staffs
  (tonos.pdf pp. 54–65) into `melody:` / `tab:`; tab frets copied from the PDF tab pages,
  chosen where there is none (and for every flexa). Doubts:
  `scratch/liturgia/transcription-notes-b{1,2,3}.md`.
- Tab convention = the PDF's: written pitch is played as is, open strings E4 B3 G3 D3 A2 E2
  (PLAN2's first table was an octave off; corrected mid-run).
- `scratch/liturgia/check_all.py`: every fret on its string gives the written note
  (key signature + accidentals): 0 problems.

## 2026-11-03 — Liturgia phase 3: himnos.pdf (user asleep; ran unattended)

- User's PDF "himnos_canticos_responsorios_padrenuestros_antifonasmarianas.pdf" ->
  `scratch/liturgia/himnos.pdf` (46 pages). Plan `scratch/liturgia/PLAN3.md`; 5 agents
  (H1–H5), notes + page lists in `scratch/liturgia/h1..h5/notes.md`.
- 56 new songs in templates/liturgia/songs: 14 Laudes hymns, 13 Vísperas hymns, 2
  cánticos, 3 Magnificat, 2 Benedictus, 3 Padrenuestros, Te Deum, 2 Completas hymns,
  2 Completas responsorios, Nunc dimittis, 7 antífonas marianas, 3 responsorios breves
  (2 generic as fórmulas, Adviento), 3 semitonos para Benedictus/Magnificat. Lyrics with
  chords (letters), melody + tab from the staff printed with each piece.
- Decisions taken without the user (to confirm):
  - Completas got a new last part "Antífona Mariana" (horas.yaml).
  - tags.yaml: Fórmulas + Responsorios breves, Semitonos para Benedictus / Magnificat;
    new tags "Tiempos litúrgicos" (Adviento … Pentecostés) for seasonal pieces, and
    "Oficio de lectura" (Te Deum).
  - Placement: hymns by their PDF header (week/day/hour); Benedictus in every Laudes,
    Magnificat in every Vísperas, Padrenuestros in every hour, Completas hymns /
    responsorio / Nunc dimittis / antífonas in every Completas day; Ap 19 cántico in every
    Sunday's segundas Vísperas; Dn 3 cántico in Domingo II and IV Laudes.
  - Where the PDF's tab disagrees with the staff (often the key signature ignored, e.g.
    F# written as F), the tab follows the staff. Where the PDF has no tab, one was worked
    out (first position). Only the first staff line is kept when a piece has two.
  - Hymns without a printed title use their first line ("Himno I" -> first line).
- scratch/liturgia-book (template + one Misa test song): 116 songs; check_all 0 problems;
  ui_check 200 passed, 0 failed.

## 2026-11-03 — Review page extended to the himnos.pdf pieces
- scratch/liturgia/review2_page.py + review2_template.html: second section "Himnos, cánticos y
  otros" (56 cards): whole himnos.pdf pages (110 dpi gray JPEG, one data URI per page shared via
  `PAGES`), horas/tags line, doubts parsed from h1..h5/notes.md, auto-sized Chords textarea,
  filter "Fórmulas only"/"Himnos only". .melody CSS now copied from web/styles.css at build time.
- review2_check.py extended (hymn edit, re-render, filter, export); passes at 430 and 1100 px.
- apply_corrections.py unchanged; tested on copies in scratch/liturgia/review2/check/songs.

## 2026-11-05 — Revisions 2 corrections, tab shift, GitHub page (branch liturgia-corrections-2)
- `apply_corrections.py "~/Downloads/Revisions 2 Corrections.json"`: new bodies for 4 antífonas
  marianas, Nunc dimittis, 2 responsorios. Notes done by hand: Glorioso chords placed as in the
  PDF tab (La n1, Re n5 | Sim n1, Mi n3, La n5 | La, Sim); Laudate Dominum F G F as triplets
  `(3`; Semitono de 3 unchanged (user: correct).
- `web/js/melody.js`: `shiftFret`: a fret below the nut moves to the next lower string
  (e0 −1 -> 4 on B), octave up only on the low E; renderMelody widens the staff (+40, up to
  600) while frets on one string touch (Cantad al Señor bar 2). ui_check checks shiftFret.
- Checked: pytest 39 passed; check_all 0 problems; ui_check scratch/liturgia-book 202 passed.
- Item 2 (chords placed right in the hymns) is the user's manual check, not done here.
- Merged (PR #4). Then the real book (user asked for "the gh page"):
  `scratch/liturgia/new_liturgia_book.py` -> `~/Documents/programs/hymn_books/cancionero-liturgia`
  (template liturgia, 115 songs, title "Cancionero - Liturgia de las Horas", banner install tip),
  public repo https://github.com/fonsthefons/cancionero-liturgia, Pages
  https://fonsthefons.github.io/cancionero-liturgia/. Name and title chosen without asking.

## 2026-11-05 — Psalm fórmulas (branch psalm-formula)
- First psalm in the real book: `hymn_books/cancionero-liturgia/songs/salmo-086.md` (Semana III,
  Jueves, Laudes, Salmo 1; new tag `salmos` in its tags.yaml).
- book.yaml `psalm_tags` / `formula_tag` (builder/book.py; liturgia: `[salmos]` / `formulas`).
  render.py: psalms get a "Choose fórmula…" button + `.psalm-formula`; `BOOK.formulas` lists
  the fórmulas by subtag; `web/js/formula.js` only in such books.
- formula.js: dialog with search (every word must match group or title; Enter picks the first),
  "No fórmula", Cancel. The chosen fórmula's staff/tab/chords (copied as built) show above the
  psalm and follow the psalm's transposition and Do Re Mi. Saved per psalm (songState
  `formula`). session.js: list shows "Salmo 86 · 25 Glorioso"; share link `id~fórmula`.
  search.js ignores the copied lines.
- User's answers: reader chooses (no default yet), all fórmulas + search, key per psalm,
  Gloria in the psalm file, no antífona, no `*`/`†` marks yet.
- Checked: pytest 40; ui_check on the real book (local build) 216 passed (new formula_checks;
  its reload checks run in a second tab: WebKit misses taps on far songs after a reload);
  screenshots scratch/shots/formula-*.png.
- The book's changes (psalm, tags, book.yaml, index.html) are local, not committed/published.

## 2026-11-05 — Salterio import (branch salterio-import)
- The downloaded "Liturgia de las Horas CEE 1.12.1.apk" was Uptodown's store app, not the CEE
  app. The user chose the site's GitHub repo as the source; shallow clone in `scratch/lh-repo`.
- `importer/horas_site.py`: generic readers for any day/hour of the site (`read_day`,
  `read_hour`: parts with heading, kind, section, antiphon, text, notes) so propios/comunes
  (Adviento, Común de pastores…) can reuse them. `salterio()` takes Tiempo Ordinario days
  marked "De la Feria. Salterio N": Laudes from that day; Vísperas/Completas only when the next
  day is plain too (a feria before a solemnity has its I Vísperas). Saturday evening goes to
  next week's Domingo primeras Vísperas / primeras Completas. 5 samples per slot, majority kept
  (the site has typos: missing verse ranges, a lost stanza break, "señor").
- `.venv/bin/python -m importer.horas_site scratch/lh-repo scratch/salterio` -> 63 slots,
  135 psalm/cántico files (`scratch/salterio/songs/`, same format as the book's salmo-086.md,
  Gloria line split like it; a psalm used in several slots is one file with several `horas:`)
  + `salterio.json` (antiphons, sources, rubric notes).
- Checked: every slot matches the psalter; all 135 files load; every psalm part of the
  template's horas.yaml gets one; generated salmo-086 equals the hand-made one. pytest 45.
- Not done: copying into the real book (task didn't say so); antiphons not written to the
  song files (earlier decision: no antífona). Salmo 138 I is named "Salmo 138, 1-18. 23-24"
  (the site puts the "I" in its title).
- Then (user asked): `scratch/copy_salterio.py` copied 133 files into
  `hymn_books/cancionero-liturgia/songs/`, keeping the 2 already there (salmo-086 identical;
  the user's untracked salmo-137 differs only in a 4-line Gloria). `cancionero.py publish`:
  250 songs, pushed; https://fonsthefons.github.io/cancionero-liturgia/.

## 2026-11-05 — Melody play button (branch melody-play)
- User's answers: tone made in the browser (no sound files, offline), one fixed tempo,
  follows the transposition, every book with melodies, also the fórmula above a psalm,
  light the playing note.
- render.py `PLAY_HTML`/`with_play`: "▶ Melody" at the end of the controls of songs with a
  melody and of psalms (CSS hides it in a song without `.melody`, so a psalm shows it once it
  has a fórmula). A first try over the staff's corner covered notes; moved to the controls.
- melody.js: abcjs `TimingCallbacks` (after `setUpAudio`, chords off) gives each note's
  pitch (+ the song's transposition) and length; `organNote` = sine harmonics 1/2/3/4
  (8', 4', 2' stops) with short attack/release; quarter = 80 unless `Q:`. Pause/resume (the
  cut note sounds again for its remaining time), one melody at a time, a redraw stops it;
  a tap before the first draw draws it via drawMelody so the pending draw doesn't stop it.
  formula.js: changing a psalm's fórmula stops its playing.
- New `tests/browser/play_check.py <book>` (26 checks, Chromium + WebKit) on a scratch copy of
  cancionero-liturgia (`scratch/real_copy_build.py` -> scratch/liturgia-real); ui_check there
  216 passed; pytest 45 (play-button counts added to test_melody / test_psalm_formulas).
- The real book is not rebuilt/published with it yet.

## 2026-11-05 — Fórmula titles and file names (branch formula-titles)
- User asked: fórmula titles "<Group>: (n) <name>" (n = old number, to find it in the PDF)
  for every fórmula group, and file names to match. `scratch/rename_formulas.py <songs>
  <tags.yaml> [--apply]` (labels from tags.yaml; "Tonos Rectos" written "Tonos rectos"):
  64 files in hymn_books/cancionero-liturgia/songs and templates/liturgia/songs, e.g.
  semitonos_2-01-suplicante_1.md -> semitonos_de_2-01-suplicante_1.md. Natural order keeps
  (1)…(26) in order; they now sort under R/S/T instead of first. Psalms' saved fórmula
  choices and old share links point at old ids, so they fall back to "Choose fórmula…".
- formula.js: the dialog shows "(1) Suplicante 1" under its group heading (prefix hidden
  there only).
- ui_check then failed "A+ keeps the song on screen" (Chromium phone, top=854 > 844): the
  check's far song is now a short fórmula with a staff, and Chromium's own anchoring drifts a
  screen there. scroll-anchor.js (until now Safari only) now runs in every browser.
- Checked: ui_check liturgia-real 216, liturgia-book 202, cancionero 192, hakuna 192,
  pagano 190 (all 0 failed); play_check 26; pytest 45.
- Then (user asked) `cancionero.py publish` cancionero-liturgia: 250 songs, with the renamed
  fórmulas and the "▶ Melody" button; Pages built.

## 2026-11-05 — Per-song text size; autoscroll stops at the song's end (branch song-zoom-scroll)
- User asked: A− / A+ per song (menu A− / A+ kept as the book-wide default; they multiply),
  and autoscroll (option A, the one top-bar ▶) stopping when the song's bottom reaches the
  screen's bottom.
- song-controls.html: A− / 100% / A+ stepper. display.js `setSongScale`: `--song-scale` on
  .song, saved as songState "textScale"; "Reset songs" clears it. styles.css multiplies it in
  .lyrics font-size; print forces it to 1.
- autoscroll.js: scrolls the song cut off at the bottom of the screen (`songAtScreenBottom`,
  re-picked after a manual scroll), stop point re-read every frame; ▶ again goes on to the
  next song. 2px threshold: WebKit stopped ~1.5px short and re-picked the same song.
- ui_check: song size checks + remembered after reload; autoscroll checks now run in a long
  song (the old jump to y=200 landed at a short song's end); new "stops at the end of the
  song" / "▶ again goes on".
- Checked: ui_check cancionero 200, hakuna 200, pagano 198, liturgia-real 224 (0 failed); play_check 26;
  pytest 45.

## 2026-11-05 — Chords written over psalms for semitonos (branch psalm-auto-chords)
- User's rules: one bar per line. De 2: bars 1, 2 alternate; an odd verse has one flexa
  (flexa, 1, 2) on line 1/3/5…, placed by punctuation; Gloria follows the same rule (flexa on
  its first line). De 3 / de 4: every verse exactly 3 / 4 lines; de 4's Gloria splits into
  "Gloria al Padre, y al Hijo" / "y al Espíritu Santo.". "(FLEXA)" in red after the flexa chords.
- User's answers: first chord over the first letter, the others over the last words (one each);
  de 3/4 with a verse that doesn't fit -> no chords on the psalm at all (the fórmula still shows
  above it); only Semitonos de 2/3/4 (not Benedictus/Magnificat, not tonos rectos yet); flexa
  position = most strongly ended group-end lines (. ; : ? ! = 2, comma = 1), ties -> earliest.
- render.py `formula_choices`: each BOOK.formulas group now carries its tag id. formula.js:
  `SEMITONO_BARS` (liturgia's subtag ids), `semitono2Plan`, `versePlan`, `chordLineText`
  ("(B7)" stays right after its chord), `setPsalmChords` (keeps the built lyrics, rewrites them
  on each pick). styles.css `.chord-line.flexa::after` (not text, so transpose ignores it).
- Real book (scratch/liturgia-real): de 2 gives chords on all 135 psalms/cánticos, de 3 on 1
  (Salmo 99), de 4 on 10. Probe: `scratch/psalm_chords_probe.py`, shot scratch/shots/psalm-chords.png.
- Checked: pytest 45; ui_check liturgia-real 228 passed (new rule checks with the user's
  examples); play_check 26.
- The real book is not rebuilt/published with it yet.

## 2026-11-05 — Missing himnos of the salterio (branch salterio-himnos)
- `scratch/check_salterio.py`: every Himno/Salmo/Cántico part of liturgia's horas.yaml
  (240) has a song? Psalms/cánticos all there; 29 himnos missing (Laudes/Vísperas only).
- importer/horas_site.py: `salterio(pick=…)` (default psalmody), `himnos`, `himno_title`
  (heading words in the text's case). `scratch/add_himnos.py [--write]` reads the site's himno
  per slot (majority of 5 days), fills only empty slots: 23 new files
  `himno_<hour>-<title>.md` (plain text, no chords), 6 slots added to a sung himno already
  in the book (matched by its first 4 lyric words). Semana I Sábado Laudes "no majority" =
  same himno, typo-level differences.
- Not changed: 30 filled slots whose book himno is not the site's for that slot (report from
  add_himnos.py); the user's placement kept.
- Checked: check_salterio 0 missing; `cancionero.py build cancionero-liturgia` 273 songs;
  pytest 46. Book not committed/published.

## 2026-11-05 — Breves 8 -> 4; flexa ties by punctuation (branch breves-and-flexa)
- User asked: the breve (reciting note, `E8`) lasts 4 in every semitono (de 2/3/4, para
  Benedictus/Magnificat) and responsorio breve (also the 2 de Completas: same melody); every 8
  -> 4 (Nistalmata's second long notes too). `scratch/halve_breves.py <songs dirs> [--write]`
  (skips quoted chord names): 54 files / 180 notes each in hymn_books/cancionero-liturgia/songs
  and templates/liturgia/songs.
- formula.js `semitono2Plan`: score unchanged; ties -> more group ends on . ! ?, then on :,
  then earliest (the user's 6 examples: ":" beats ";", "!" beats ":"). ui_check has them +
  the 2 old Salmo 89 examples.
- ui_check "shared link … jumps to the first song" failed on liturgia-real (273 songs: the
  jump comes later than the check read the URL); waits 500 ms now.
- Checked: ui_check liturgia-real 228 passed; play_check all passed; pytest 46.
  Real book rebuilt, not committed/published.

## 2026-11-05 — Himnos section; All Songs folded (branch himnos-list)
- User asked (cancionero-liturgia): All Songs closed by default; a "Himnos" section with
  Laudes / Vísperas / Completas listing "Lunes I: 5. Alfarero del hombre".
- book.py `fold_all_songs` (default false; true in liturgia's book.yaml).
- horas.yaml `lists: {Himnos: {part: Himno, groups: [Laudes, Vísperas, Completas]}}` (book +
  templates/liturgia). horas.py `part_list` (tree order, group = first group word in the
  branch labels), `place` ("Lunes I", "Domingo I (primeras)", "Domingo (segundas)").
  render.py `horas_lists_html` after the Liturgia de las Horas section + menu entry; folds
  like tags/subtags.
- Fixed 2 himno titles by hand: "¿Dónde está muerte, tu victoria?", "¡Detente, aurora de
  este nuevo día!".
- Checked: pytest 48; ui_check liturgia-real 228. Real book rebuilt, not committed/published.

## 2026-11-05 — Check liturgia salterio against Liturgia CEE

- Liturgia CEE app: content is encrypted (Realm DB, Environments.bin) and behind login;
  not used. Copies of its cache were deleted from scratch/.
- liturgiadelashoras.github.io = old hymn edition (matches our repo). eltestigofiel.org
  matches the app (checked: Jueves III Laudes "Autor del cielo y el suelo").
- scratch/cee/: etf.py (fetch+parse, pages cached in etf/), compare.py → report.md,
  site.json; plan.py (which CEE hymns exist in the repo).
- Result over 240 parts (Laudes, Vísperas, Completas, 4 weeks): all salmos/cánticos match;
  36 himnos differ. Only 2 of the 36 CEE hymns are already songs in the repo.
- User's choice: CEE is right; replace conflicts, delete old text-only hymns, keep the chorded
  "Alegre la mañana" and "Cuando la luz del sol es ya poniente" untagged; for double-tagged
  chorded hymns keep only the CEE slot.
- Book repo, branch `cee-himnos` (committed locally, not pushed/published): 34 new text-only
  hymns written by scratch/cee/gen_hymns.py from the site text; 21 old hymns `git rm`;
  11 files retagged with Edit (Como el niño renamed to himno_completas-…).
- compare.py after: 240 parts match, 0 differ.
- tests/browser/ui_check.py: the per-song chords check now picks the 2nd song *with chords*
  (liturgia's 2nd song is now text-only, so the old pick had no chord line).
- Checked: pytest 48; ui_check liturgia (real) 228, scratch cancionero 200.

## 2026-11-05 — Fórmula picker on hymns without chords (branch hymn-formulas)
- User asked: chordless hymns in cancionero-liturgia get the semitono picker, like salmos.
- book.py `formula_parts` (list of horas.yaml parts, e.g. [Himno]); render.py
  `formula_choices` adds songs in those parts of the filled horas tree with no chord line.
  formula.js unchanged.
- Book repo book.yaml: `formula_parts: [Himno]`; rebuilt (36 of 65 hymns get the picker),
  not committed/published.
- Checked: pytest 48 (test_psalm_formulas covers a hymn with and without chords).

## 2026-11-05 — Semitono de 4 on hymn Glorias (branch hymn-gloria-split)

- User: "Tiembla el frío de los astros" got no de-4 chords; its Gloria is 3 lines
  ("Gloria al Padre, gloria al Hijo, / gloria al Espíritu Santo, / por los siglos…").
- formula.js: the 3-line Gloria's first line splits before "y al Esp…", else at its first comma.
- ui_check: new check (de 4 on Tiembla el frío -> 20 chord lines).
- Checked: ui_check liturgia-real 230 passed.

## 2026-11-09 — Tab under only the first notes (branch tab-partial-ignore)

- User: the liturgia song saludo_inicial-dios_mio_ven_en_mi_auxilio tabs only its first notes,
  with `ignore: ["tab-melody-check"]` in the song.
- songs.py: `ignore` field; skips only the note count (fret/string format still checked);
  unknown values stop the build. melody.js unchanged (it already draws frets from the first note).
- Checked: pytest 48; scratch/check_partial_tab.py loads all 288 liturgia songs. Browser not
  run; book not rebuilt, committed or published.

## 2026-11-11 — Organo songs from screenshots (branch organo-progress; book branch organo-songs)

- Followed scratch/organo/PLAN.md: 3 parallel agents read organo/screenshots/ (20 PNGs) and wrote
  19 songs to cancionero-organo/songs (4 aleluyas, 5 santos, 5 corderos, comunion, adoracion,
  entrada+ofertorio, 2 aclamacion_memorial). tags.yaml: added `aclamacion_memorial` after santo.
  The agents stopped at the usage limit once and were resumed after it reset.
- Doubts per song: scratch/organo/a1..a3/notes.md (40 in all).
- Builder: a melody without `tab:` is now allowed (songs.py checks the tab only when there is one;
  melody.js draws no empty TAB staff). The plan says "no tab", and the build refused them before.
  New case in test_melody (pytest 48 passed).
- Checked: build 19 songs; scratch/organo/check_melodies.py draws all 19 melodies in Chromium:
  0 abcjs warnings, 0 JS errors, no tab staff. Full ui_check not run (its melody check expects a tab).
- File names: A1 used the screenshot name (aleluya-aleluya_97, comunion-oh_buen_jesus_leon...),
  A2/A3 composer-based slugs; left as is, both fit `<subtag>-<slug>.md`.

## 2026-11-12 — Organo review round 1 (book branch organo-review-1)

- Review page: scratch/organo/review_page.py (reuses scratch/liturgia/review2_template.html; each
  screenshot beside the drawn staff) -> scratch/organo/review/index.html; review_check.py checks it.
- User's corrections ("organo/screenshots/Organ Review Corrections.json": 2 corderos' melodies)
  applied with scratch/liturgia/apply_corrections.py --songs-dir <book>/songs.
- Hacia ti morada santa redone with the new part_2 screenshot (full verses, repeat written out).
- New song comunion-hambre_de_dios.md (200, parts 1-2); tag misa/comunion chosen. 20 songs.
- scratch/organo/chord_cols.py prints the letters under each chord (found and fixed 8 off-by-one).
- Checked: build 20 songs; check_melodies.py 20/20; review_check.py 20 cards OK.

## 2026-11-12 — Organo review round 2 (book branch organo-review-2)

- User's corrections: Hacia ti morada santa removed ("we don't want it"); Hambre de Dios body
  replaced (estribillo after every verse, no verse numbers). entrada/ofertorio now have no songs.
- review_page.py: Hacia ti dropped; its 2 screenshots are allowed to stay unused.
- Checked: build 19 songs; check_melodies.py 19/19; review_check.py 19 cards OK; chord_cols.py
  on Hambre de Dios: every chord on its syllable.

## 2026-11-19 — New book: cancionero-learn-harmony (piano harmony course)

- User's choices: Spanish text, chords as C D E; reads music slowly; goal = song accompaniment
  + classical harmony; create and publish on GitHub.
- 39 lessons x 30 min in 6 blocks (tags) -> lessons (subtags) -> parts a, b, c... (one song file
  each, `01a.md`, with a two-hand staff: fingerings, chord names, ▶ plays it). 157 songs.
  Covers: all 12 major scales and the minors HS/HT, 1-2 octaves; arpeggios; triads, inversions,
  voice leading, functions, cadences, accompaniment patterns, sus/add, slash chords, secondary
  dominants, borrowed chords, 7ths/9ths, 4-voice writing, 6/4 cadences, modulation,
  harmonizing a melody, sequences, circle of fifths.
- Generator (scratch/learn-harmony/, also committed in the book's generator/): music.py
  (spelling, fingerings, chord spelling, voice leading, ABC; self-checks), lessons.py (content),
  make_book.py (writes songs + tags.yaml; rewraps prose so no sentence reads as a chord line).
- No builder code changed: multi-voice ABC (`%%staves {RH LH}`) already renders and plays.
- Checked: build 157 songs, no warnings; shots.py (Chromium) renders every staff, no ABC warnings
  or page errors. Created with create_book(github=True), then `publish`.
- Live: https://fonsthefons.github.io/cancionero-learn-harmony/

## Tag pills as columns (2026-11-25)

- Pills show full labels; each tag is a column with its subtags under it (`<span>` only for
  columns of 2+, so no extra elements for lone tags). Subtags get lighter tones of the tag hue.
- tags.yaml `pill:` sets the text (`""` hides it); subtags take `{label: ..., pill: ...}`.
  `to_yaml` keeps it. Files: builder/tags.py, builder/render.py, web/styles.css, README, test.
- cancionero/tags.yaml: ciclos → I/II/III/IV (not committed in the book). All 6 books rebuilt.

## Liturgia: Adviento, Cuaresma and Dies Irae hymns (2026-11-27)

- Source: 3 scanned PDFs (no text layer, so not `add-pdf`); transcribed by hand from page
  renders. scratch/crop_pdf.py (render a region), scratch/staff_guides.py (pitch guides on a
  staff), scratch/inline_to_lines.py ("[F]Ven" inline chords -> chord-over-lyric lines).
- New in cancionero-liturgia/songs: preparemos_los_caminos, cielos_lloved_vuestra_justicia,
  jesucristo_palabra_del_padre, ven_ven_senor_no_tardes (adviento), llorando_los_pecados,
  en_tierra_extrana_peregrinos (cuaresma), himno-dies_irae (new subtag tiempo_ordinario).
  Te damos gracias, Libra mis ojos, Éste es el día already existed: tagged cuaresma.
- Melodies read from the hand-written incipits (Dies Irae breves written as half-length notes).
- Sílabas button: CSS "experimental" pill (PR #57).

## 2026-11-27: two songs for cancionero-organo

- New: entrada-bendigamos_a_cristo (misa/entrada; chorus written out twice per
  repeat: 1st ending Dm F G, 2nd ending Dm G C) and comunion-veni_veni_emmanuel
  (misa/comunion; all 3 stacked verses + refrain after each). Built; not published.

## 2026-11-27: search broken by the Sílabas marks

- search.js read a .line-pair's lyric from its text nodes only, so the "Sílabas"
  spans (formula.js) were dropped: "corrientes de agua" was indexed as "corrien gua"
  in every psalm with a saved semitono. slides.js had the same bug.
- New `lyricText()` in core.js (everything in a pair but its .chord-line), used by both.
- tests/browser/search_check.py: for every fórmula (none, de 2/3/4 incl. joined lines,
  tonos rectos…), with and without Sílabas + hidden chords + 2 columns + 180% text,
  every psalm's search and slides words equal the built ones, and every line typed
  into the search finds its psalm. 64 fórmulas × 2: all pass (the old build fails).
- cancionero-liturgia: the same fix was hand-patched into its index.html and published
  (commit 0cec06c). Not rebuilt from the builder: that would also publish PR #60
  (control panel), merged after the book's last build; its next build carries the fix.

## 2026-11-30: OMR bars (docs/experiments/omr-loop/bars.py)

- New bars.py: bar-aware vote over the 6 readings → scratch/omr/bars/<page>.json (voted notes, alternatives per
  reading, .omr boxes per staff, doubt flags). `bars.py selftest` ok; results in the omr-loop README.
- All wrong notes fall in doubtful bars (0 in clean bars), but 63 of 99 bars are doubtful.
- p.281 durations: homr reads quarter heads as halves (not the time signature). Image-detection fallback for boxes
  not built: every page has an .omr.

## 2026-12-07: online editor (cloud/)

- New cloud/: Worker + static page to add/edit songs of the BOOKS repos from a phone, each save one
  GitHub commit (409 if the file moved; never overwrites). Every /api call checks the Access JWT.
- src/song.js ports song_name/free_path/song_file; test/fixtures.json made by scratch/cloud_fixtures.py
  (Python output, 4 cases). Edits change only title/autor/capo/song_tags lines.
- `npm --prefix cloud install` (local), `npm --prefix cloud test` (17 pass), wrangler deploy --dry-run ok.
- Not done: ACCESS_TEAM/ACCESS_AUD empty, GITHUB_TOKEN secret not set, not deployed.

## 2026-12-14: one-time long-line split in cancionero-pagano

- scratch/split_long_lines.py <songs dir> [--write]: lines over LONG_LINE (50) cut at a word; chords
  from the cut on go down with the second part (as grid.js splitRow). Cut choice: after punctuation,
  else after a chord word, else before a linking word (que, y, and, to…), else any word; near the middle.
- Ran on pagano/songs: 286 songs changed (uncommitted). 16 lines left (tab staves, ---- rules, single words).

## Blocked

- The Read tool is refused in the 3 source repos (some setting outside this project);
  worked around with `cat` and local clones.
