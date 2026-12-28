"""Check the one-song view (book.yaml one_song_view, web/js/one-song.js) in Chromium and
WebKit at phone size: only the tapped and the session songs are shown, the page doesn't
move when it shouldn't, and search, transpose, printing, slides, shared links, the
tutorial work with hidden songs.

Usage: .venv/bin/python tests/browser/one_song_check.py
(builds its own book in scratch/one-song-book)
"""
import os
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

BOOK = scratch / "one-song-book"
shutil.rmtree(BOOK, ignore_errors=True)
(BOOK / "songs").mkdir(parents=True)
(BOOK / "book.yaml").write_text("title: One\none_song_view: true\n", encoding="utf-8")
VERSE = "G        C        D\nla la la la la la la\nEm       Am\nlo lo lo lo lo\n"
for i in range(1, 31):
    extra = "song_tags:\n  misa: []\n"
    words = "palabraunica\n" if i == 17 else ""
    (BOOK / "songs" / f"s{i:02}.md").write_text(
        f"---\ntitle: Song {i:02}\n{extra}---\n\n{(VERSE + chr(10)) * 3}{words}", encoding="utf-8")
build_book(load_book(BOOK))
URL = (BOOK / "index.html").as_uri()

SHOWN = """() => [...document.querySelectorAll('main.songs > .song')]
    .filter((s) => getComputedStyle(s).display !== 'none')
    .sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top).map((s) => s.id)"""
TOP = "(id) => Math.round(document.getElementById(id).getBoundingClientRect().top)"
# Lands as a browser's fragment jump does: just under the top bar.
LANDED = """(id) => { const top = document.getElementById(id).getBoundingClientRect().top;
    return top >= -1 && top < 120; }"""
TAP = "(id) => document.querySelector(`#index .song-list a[href='#${id}']`).click()"
BUTTON = "(id) => document.querySelector(`#${id} [data-action='session-toggle']`).click()"
fails = []


def check(name, ok, got=""):
    print(("ok   " if ok else f"FAIL {got!r} ") + name)
    if not ok:
        fails.append(name)


def run(kind):
    with sync_playwright() as p:
        browser = getattr(p, kind).launch()
        context = browser.new_context(viewport={"width": 390, "height": 844})
        errors = []

        def new_page(url=URL):
            page = context.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            page.wait_for_timeout(300)
            return page

        def shown(name, want):
            got = page.evaluate(SHOWN)
            check(f"{kind}: {name}", got == want, got)

        def landed(name, song):
            page.wait_for_timeout(300)
            check(f"{kind}: {name}", page.evaluate(LANDED, song), page.evaluate(TOP, song))

        def stays(name, song, action):
            before = page.evaluate(TOP, song)
            action()
            page.wait_for_timeout(400)
            after = page.evaluate(TOP, song)
            check(f"{kind}: {name}", abs(after - before) <= 2, (before, after))

        # First visit: the tutorial's song step boxes a hidden song's controls.
        page = new_page()
        page.click('[data-action="tour-next"]')
        page.wait_for_timeout(500)
        chips = page.locator(".tour-chip:visible").count()
        check(f"{kind}: tutorial labels the example song's controls", chips == 5, chips)
        page.click('[data-action="tour-skip"]')
        shown("nothing shown after the tutorial", [])

        page.evaluate(TAP, "song-s10")
        landed("first tap lands on the song", "song-s10")
        shown("only the tapped song", ["song-s10"])
        check(f"{kind}: contents still shown", page.locator("#index").is_visible())

        stays("+ Session on the tapped song doesn't move it", "song-s10", lambda: page.evaluate(BUTTON, "song-s10"))
        page.evaluate("() => setSession(['song-s05', 'song-s10', 'song-s12'])")
        shown("tapped song in the session: session order", ["song-s05", "song-s10", "song-s12"])
        page.evaluate("() => setSession(['song-s05', 'song-s12', 'song-s10'])")
        shown("reordering moves the tapped song too", ["song-s05", "song-s12", "song-s10"])
        page.evaluate(TAP, "song-s12")
        landed("tap on a session song in the contents lands", "song-s12")
        shown("it keeps its session place", ["song-s05", "song-s12", "song-s10"])
        page.evaluate(TAP, "song-s10")
        page.evaluate("() => setSession(['song-s05', 'song-s10', 'song-s12'])")
        stays("removing the tapped song with its button keeps it", "song-s10", lambda: page.evaluate(BUTTON, "song-s10"))
        shown("removed song still shown", ["song-s10", "song-s05", "song-s12"])
        page.evaluate("() => document.getElementById('song-s12').scrollIntoView()")
        stays("removing a session song with its button keeps it", "song-s12", lambda: page.evaluate(BUTTON, "song-s12"))
        shown("it is now the song being read", ["song-s12", "song-s05"])

        page.evaluate(TAP, "song-s10")  # #song-s10 is still the hash: no hashchange
        landed("tap on the current #hash lands", "song-s10")
        shown("current #hash song shown again", ["song-s10", "song-s05"])

        page.evaluate("() => { setDrawerOpen(true); document.querySelector(\".session-list a[href='#song-s05']\").click(); }")
        landed("session list link lands", "song-s05")
        shown("tapped session song right under the contents", ["song-s05"])
        page.go_back()
        landed("back goes to the previous song", "song-s10")

        # Back returns to the spot in the contents where the song was tapped.
        for tapped in ["song-s02", "song-s03"]:
            page.evaluate("() => scrollTo(0, 300)")
            page.wait_for_timeout(300)
            page.evaluate(TAP, tapped)
            landed(f"tap from the contents lands on {tapped}", tapped)
            page.go_back()
            page.wait_for_timeout(500)
            y = page.evaluate("scrollY")
            check(f"{kind}: back from {tapped} returns to the contents spot", abs(y - 300) <= 2, y)
            page.go_forward()
            landed(f"forward lands on {tapped} again", tapped)

        # Search finds a hidden song.
        page.fill(".topbar .search input", "palabraunica")
        page.click(".topbar .search-result")
        landed("search result lands on a hidden song", "song-s17")
        shown("search result shown", ["song-s17", "song-s05"])

        # Transpose, then the song is hidden and shown again.
        page.click('#song-s17 [data-action="transpose-up"]')
        chords = page.evaluate("() => ['song-s17'].map((id) => document.querySelector(`#${id} .chord-line`).textContent)")
        check(f"{kind}: transpose", chords[0].startswith("Ab"), chords)
        page.evaluate(TAP, "song-s01")
        landed("song changed while hidden lands", "song-s01")

        slides = page.evaluate("() => ['song-s01', 'song-s02'].map((id) => JSON.stringify(slideVerses(id)))")
        check(f"{kind}: slide lyrics of a hidden song keep their lines",
              slides[0] == slides[1] and slides[1].count('"text"') == 6, slides[1])

        # Printing.
        order = [f"song-s{i:02}" for i in range(1, 31)]
        page.evaluate("() => { window.print = () => {}; }")
        page.emulate_media(media="print")
        shown("printing the book shows every song, in book order", order)
        page.emulate_media(media="screen")
        page.evaluate("""() => { openPrint(true); const d = document.getElementById('print-dialog');
            d.close('print'); }""")
        page.wait_for_timeout(200)
        page.emulate_media(media="print")
        shown("printing the session: its songs only", ["song-s05"])
        page.emulate_media(media="screen")
        page.evaluate("() => dispatchEvent(new Event('afterprint'))")
        shown("view restored after printing", ["song-s01", "song-s05"])

        page.close()
        page = new_page()

        def put(song, top):
            page.evaluate("([id, top]) => scrollBy(0, document.getElementById(id).getBoundingClientRect().top - top)",
                          [song, top])
            page.wait_for_timeout(400)

        def still(name, action):
            before = page.evaluate("scrollY")
            action()
            page.wait_for_timeout(400)
            after = page.evaluate("scrollY")
            check(f"{kind}: {name}", after == before, (before, after))

        # Autoscroll takes the song cut off on screen, not the first one in the book.
        page.evaluate("() => { location.hash = ''; setSession(['song-s20', 'song-s05']); }")
        page.reload()
        page.wait_for_timeout(300)
        put("song-s20", 600)
        got = page.evaluate("songAtScreenBottom()?.id")
        check(f"{kind}: autoscroll follows screen order", got == "song-s20", got)

        # The song being read holds its place while songs above it change height.
        page.evaluate("() => setSession(['song-s30', 'song-s05', 'song-s12', 'song-s15', 'song-s16'])")
        put("song-s12", 100)
        for name, action in [
            ("A+", "() => setTextScale(1.8)"),
            ("A-", "() => setTextScale(1)"),
            ("2 columns", "() => actionHandlers['toggle-all-columns']()"),
            ("hide chords", "() => actionHandlers['toggle-all-chords']()"),
            ("chords back", "() => actionHandlers['toggle-all-chords']()"),
            ("A+ on one song", "() => setSongScale(document.getElementById('song-s05'), 2)"),
            ("reset all", "() => actionHandlers['reset-songs']()"),
        ]:
            stays(f"{name} keeps the song being read", "song-s12", lambda: page.evaluate(action))

        # Which song holds its place when the session changes.
        page.evaluate("() => setSession(['song-s05', 'song-s12'])")
        put("song-s05", 700)
        still("reorder while on the contents doesn't scroll", lambda: page.evaluate("() => setSession(['song-s12', 'song-s05'])"))
        page.evaluate("() => setSession(['song-s05', 'song-s12', 'song-s15'])")
        put("song-s12", 90)
        stays("a sliver under the top bar isn't the anchor", "song-s12",
              lambda: page.evaluate("() => setSession(['song-s12', 'song-s05', 'song-s15'])"))

        # Adding with a Session button doesn't change the tapped song.
        page.evaluate("() => setSession(['song-s05'])")
        page.evaluate(TAP, "song-s10")
        page.wait_for_timeout(300)
        page.evaluate(BUTTON, "song-s07")  # an add, on a song that isn't the tapped one
        shown("adding keeps the tapped song", ["song-s10", "song-s05", "song-s07"])
        page.evaluate("() => setSession([])")
        page.close()

        # First visit with #song-id: the tutorial is up, so the page stays at the top.
        first = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
        first.on("pageerror", lambda e: errors.append(str(e)))
        first.goto(URL + "#song-s22")
        first.wait_for_timeout(800)
        state = first.evaluate("[scrollY, Boolean(tour)]")
        check(f"{kind}: first visit with #song-id stays at the top under the tutorial", state == [0, True], state)
        got = first.evaluate(SHOWN)
        check(f"{kind}: its song is shown under the contents", got == ["song-s22"], got)
        first.context.close()

        # Loading with #song-id, and with a shared session link.
        page = new_page(URL + "#song-s22")
        landed("load with #song-id lands", "song-s22")
        shown("load with #song-id", ["song-s22"])
        page.close()
        page = new_page(URL + "?session=song-s07,song-s03")
        landed("shared session link lands", "song-s07")
        shown("shared session link", ["song-s07", "song-s03"])
        height = page.evaluate("document.documentElement.scrollHeight")
        page.close()

        check(f"{kind}: no errors", not errors, errors)
        print(f"     page height with 2 of 30 songs: {height}")
        browser.close()


for kind in ["chromium", "webkit"]:
    run(kind)
print("FAILED:" if fails else "all passed", fails or "")
sys.exit(1 if fails else 0)
