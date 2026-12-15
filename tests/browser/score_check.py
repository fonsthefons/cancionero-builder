"""Check the choir score (web/js/score.js) in WebKit at phone size: it draws, hiding Piano
keeps the chord symbols and drops staves, the choice is remembered, tapping a note lights
it, the song's transpose redraws the key, play/pause toggles the button, in 6/8 play starts
at the tapped note; and no score.js top-level name is declared in another web/js file.

Usage: .venv/bin/python tests/browser/score_check.py
(builds its own book in scratch/score-book from tests/fixtures/maria.musicxml)
"""
import os
import re
import shutil
import sys
from pathlib import Path

root = Path(__file__).parents[2]
scratch = root / "scratch"
sys.path.insert(0, str(root))
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(scratch / "browsers"))

from playwright.sync_api import sync_playwright  # noqa: E402

from builder.book import load_book  # noqa: E402
from builder.build import build_book  # noqa: E402
from importer.mscz import convert, header, lyrics  # noqa: E402
from importer.songfile import write_song  # noqa: E402

BOOK = scratch / "score-book"
shutil.rmtree(BOOK, ignore_errors=True)
BOOK.mkdir(parents=True)
(BOOK / "book.yaml").write_text("title: Coro\n", encoding="utf-8")
abc = convert(root / "tests" / "fixtures" / "maria.musicxml")
write_song(load_book(BOOK), header(abc, "T"), header(abc, "C"), None, None, {}, lyrics(abc),
           key=header(abc, "K"), score=abc)
# 6/8: abcjs beats are dotted quarters here; one pitch per measure (C D E F G) to check seek -> sound
SIX_EIGHT = 'X:1\nT:Six Eight\nM:6/8\nL:1/8\nQ:1/4=120\nK:C\nV:1 name="Soprano"\n[V:1] C3 C3 | D3 D3 | E3 E3 | F3 F3 | G3 G3 |]'
write_song(load_book(BOOK), "Six Eight", "", None, None, {}, "La la", key="C", score=SIX_EIGHT)
build_book(load_book(BOOK))
URL = (BOOK / "index.html").as_uri()

MARIA = '.song:not([data-title="Six Eight"])'
STAVES = f"() => document.querySelectorAll('{MARIA} .score-paper .abcjs-staff').length"
CHORDS = f"() => document.querySelectorAll('{MARIA} .score-paper .abcjs-chord').length"
KEY = f"() => document.querySelector('{MARIA} .score-paper .abcjs-key-signature')?.outerHTML"
PLAY = f"{MARIA} .score .score-button[aria-label='Play']"
# no sideways scrolling: the long chant measures are cut by invisible bars (importer/mscz.py) so lines wrap
OVERFLOW = f"() => {{ const p = document.querySelector('{MARIA} .score-paper'); return [p.scrollWidth, p.clientWidth]; }}"
fails = []


def check(name, ok, got=""):
    print(("ok   " if ok else f"FAIL {got!r} ") + name)
    if not ok:
        fails.append(name)


def chip(row, name):
    return f"{MARIA} .score-row:has(.score-label:text-is('{row}')) .score-chip:text-is('{name}')"


with sync_playwright() as p:
    browser = p.webkit.launch()
    page = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def load():
        page.goto(URL)
        page.evaluate("() => document.querySelector('[data-action=tour-skip]')?.click()")
        page.locator(MARIA).scroll_into_view_if_needed()
        page.wait_for_selector(f"{MARIA} .score-paper svg", timeout=5000)

    load()
    staves, chords = page.evaluate(STAVES), page.evaluate(CHORDS)
    check("score draws", staves > 0 and chords > 0, (staves, chords))
    sw, cw = page.evaluate(OVERFLOW)
    check("no sideways scroll at 390", sw <= cw, (sw, cw))
    chip_names = page.locator(f"{MARIA} .score-row:has(.score-label:text-is('See')) .score-chip").all_text_contents()
    check("chords is no part chip", "chords" not in chip_names and "Piano" in chip_names, chip_names)

    page.click(chip("See", "Piano"))
    page.wait_for_timeout(300)
    got = (page.evaluate(STAVES), page.evaluate(CHORDS))
    check("hiding Piano keeps the chord symbols, fewer staves", got[0] < staves and got[1] > 0, (staves, got))
    sw, cw = page.evaluate(OVERFLOW)
    check("no sideways scroll with Piano hidden", sw <= cw, (sw, cw))

    load()
    pressed = page.get_attribute(chip("See", "Piano"), "aria-pressed")
    check("hidden Piano remembered after reload", pressed == "false", pressed)

    note = page.locator(f"{MARIA} .score-paper .abcjs-note").nth(12)
    note.click(force=True)
    page.wait_for_timeout(200)
    lit = note.evaluate("(n) => n.classList.contains('score-now')")
    check("tapping a note lights it", lit, page.evaluate("() => document.querySelectorAll('.score-now').length"))
    last = page.locator(f"{MARIA} .score-paper .abcjs-note").last  # after the invisible bars of the verses
    last.click(force=True)
    page.wait_for_timeout(200)
    check("tapping the last note lights it", last.evaluate("(n) => n.classList.contains('score-now')"))

    key = page.evaluate(KEY)
    page.click(f"{MARIA} [data-action='transpose-up']", force=True)
    page.wait_for_timeout(300)
    check("transpose changes the drawn key", page.evaluate(KEY) != key)

    page.click(PLAY, force=True)
    playing = page.text_content(PLAY)
    page.wait_for_timeout(300)
    page.click(PLAY, force=True)
    check("play then pause toggles the button", (playing, page.text_content(PLAY)) == ("⏸", "▶"),
          (playing, page.text_content(PLAY)))

    # Tap the 1st F (4th measure) of the 6/8 song: the first note played must be that F (midi 65)
    six = page.locator(".song[data-title='Six Eight']")
    six.scroll_into_view_if_needed()
    page.wait_for_selector(".song[data-title='Six Eight'] .score-paper svg", timeout=5000)
    page.evaluate("() => { window.played = []; const f = scoreOrganNote;"
                  " scoreOrganNote = (out, midi, ...rest) => { played.push(midi); f(out, midi, ...rest); }; }")
    # on the note head: a tap that lands on a staff line misses in abcjs (it then reads layerX/Y)
    six.locator(".score-paper .abcjs-note").nth(6).locator("path").first.click(force=True)
    six.locator(".score-button[aria-label='Play']").click(force=True)
    page.wait_for_timeout(300)
    six.locator(".score-button[aria-label='Play']").click(force=True)
    first = page.evaluate("() => played[0]")
    check("6/8: play starts at the tapped note", first == 65, page.evaluate("() => played"))

    page.set_viewport_size({"width": 1100, "height": 844})
    page.wait_for_timeout(500)
    sw, cw = page.evaluate(OVERFLOW)
    check("no sideways scroll at 1100", sw <= cw, (sw, cw))

    # zoom in to the max and back out past the min: the score always fits the screen, the page never gets wider
    load()
    for lab in ["Zoom in"] * 4 + ["Zoom out"] * 9:
        page.click(f"{MARIA} .score-button[aria-label='{lab}']")
        sw, cw = page.evaluate(OVERFLOW)
        page_w = page.evaluate("() => [document.documentElement.scrollWidth, innerWidth]")
        check("zoomed in: no sideways scroll", sw <= cw + 1 and page_w[0] <= page_w[1], (sw, cw, page_w))
        # the Text below must not cut the staves
        cut = page.evaluate(f"() => document.querySelector('{MARIA} .score-paper svg').getBoundingClientRect().bottom"
                            f" - document.querySelector('{MARIA} .score-paper').getBoundingClientRect().bottom")
        check("zoom: staves not cut at the bottom", cut <= 1, cut)

    check("no page errors", not errors, errors)
    browser.close()

# Classic scripts share one global scope: a score.js name in another web/js file overrides one of them.
TOP = re.compile(r"^(?:async\s+)?(?:function\*?|const|let|var|class)\s+(\w+)", re.M)
js = root / "web" / "js"
mine = set(TOP.findall((js / "score.js").read_text(encoding="utf-8")))
clash = sorted(f"{name} ({other.name})" for other in js.glob("*.js") if other.name != "score.js"
               for name in mine & set(TOP.findall(other.read_text(encoding="utf-8"))))
check("score.js top-level names are its own", not clash, clash)

print("FAILED:" if fails else "all passed", fails or "")
sys.exit(1 if fails else 0)
