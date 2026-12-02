"""Full check of index.html in Chromium and WebKit (Safari's engine) at phone,
iPad and laptop sizes: chord alignment, fit, transposition, and every UI feature.

Usage: .venv/bin/python tests/browser/ui_check.py <book folder> [--shots]
(build the book first; browsers are installed in scratch/browsers, see README)
"""
import json
import os
import sys
from pathlib import Path

here = Path(__file__).parent
scratch = here.parent.parent / "scratch"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(scratch / "browsers"))
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
BOOK = (Path(_args[0]).resolve() / "index.html").as_uri()
KEY = None  # storage prefix, read from the page's BOOK constant
CHECKS = str(here / "checks.js")
SHOTS = scratch / "shots"
SHOTS.mkdir(exist_ok=True)
TAKE_SHOTS = "--shots" in sys.argv

from playwright.sync_api import sync_playwright  # noqa: E402

DEVICES = {
    "phone": dict(viewport={"width": 390, "height": 844}, device_scale_factor=3, has_touch=True),
    "ipad": dict(viewport={"width": 820, "height": 1180}, device_scale_factor=2, has_touch=True),
    "laptop": dict(viewport={"width": 1440, "height": 900}),
}

failures = []


passes = []


def check(label, cond, detail=""):
    if cond:
        passes.append(label)
    else:
        print(f"  FAIL {label}" + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(label)


def open_book(context):
    page = context.new_page()
    errors = []
    # Not a script error: the browser's notice that some resizes (songs laid out
    # after scroll-anchor.js scrolled) are reported next frame instead.
    benign = "ResizeObserver loop completed with undelivered notifications."
    page.on("pageerror", lambda e: str(e) != benign and errors.append(str(e)))
    page.goto(BOOK)
    page.add_script_tag(path=CHECKS)
    global KEY, A_ID, A_T, B_ID, B_T, H_ID, H_T, H_SEARCH
    KEY = page.evaluate("BOOK.storagePrefix")
    # Three songs with chords, in page order: A, B, H (H is added to the session first)
    (A_ID, A_T), (B_ID, B_T), (H_ID, H_T) = page.evaluate(
        "[...document.querySelectorAll('.song')].filter(s => s.querySelector('.chord-line')"
        " && document.querySelectorAll(`.song[data-title=\"${s.dataset.title}\"]`).length == 1)"
        ".slice(0, 3).map(s => [s.id, s.dataset.title])")
    H_SEARCH = page.evaluate("t => t.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase()", H_T)
    return page, errors


def skipped_song_checks(context):
    """Off-screen songs are skipped (content-visibility) so big books don't crash
    phones. Fresh page, no checks.js: jumps must still land below the top bar."""
    page = context.new_page()
    page.goto(BOOK)
    page.wait_for_timeout(300)
    n = page.evaluate("document.querySelectorAll('.song').length")
    song = lambda i: f"document.querySelectorAll('.song')[{i}]"  # noqa: E731
    lyric_shown = lambda i: page.evaluate(  # noqa: E731
        f"{song(i)}.querySelector('.lyrics').checkVisibility({{contentVisibilityAuto: true}})")
    far = max(n - 10, 0)  # not the last songs: the page ends before they reach the top
    check("songs far off screen are skipped", not lyric_shown(far))
    for i in sorted({2, n // 2, far}):
        page.evaluate("scrollTo(0, 0)")
        page.evaluate(f"location.hash = {song(i)}.id")
        page.wait_for_timeout(500)
        top = page.evaluate(f"{song(i)}.getBoundingClientRect().top")
        check(f"jump to song {i + 1}/{n} lands below the top bar", 50 <= top <= 120, f"top={top}")
    page.evaluate("setTextScale(1.5)")
    page.wait_for_timeout(500)
    top = page.evaluate(f"{song(far)}.getBoundingClientRect().top")
    # scroll-anchor.js keeps it in every browser (Chromium's own anchoring drifted a
    # screen among the liturgia fórmulas). Before skipping, A+ lost the place by thousands of px.
    check("A+ keeps the song on screen", 0 <= top < page.viewport_size["height"], f"top={top}")
    page.evaluate("setTextScale(1)")
    page.evaluate("scrollTo(0, 0)")
    page.emulate_media(media="print")
    check("printing renders every song", lyric_shown(far))
    page.emulate_media(media="screen")
    page.evaluate("localStorage.clear()")
    page.close()


def layout_checks(page, label):
    a = page.evaluate("alignmentReport()")
    check(f"{label}: {a['chords']} chords / {a['lines']} lines exactly aligned", a["bad"] == 0, a["examples"])
    f = page.evaluate("fitReport()")
    return a, f


def run(engine_name, engine):
    print(f"\n===== {engine_name} =====")
    browser = engine.launch()
    for device, opts in DEVICES.items():
        print(f"--- {device}")
        context = browser.new_context(**opts)
        # Pretend the tutorial was seen, so the tour doesn't cover every other check.
        context.add_init_script(
            "const get = Storage.prototype.getItem;"
            "Storage.prototype.getItem = function (k) { return k.endsWith('tutorialSeen') ? '1' : get.call(this, k); };")
        page, errors = open_book(context)
        name = f"{engine_name}-{device}"

        _, fit = layout_checks(page, "default")
        check(f"every song fits the width (font {fit['fontPx']})", fit["overflowing"] == 0, fit["examples"])
        check("page never scrolls sideways", not fit["pageScrollsSideways"])

        page.evaluate("columnsSetting.toggleGlobal()")
        _, fit2 = layout_checks(page, "2 columns")
        check(f"2 columns: every song fits (font {fit2['fontPx']})", fit2["overflowing"] == 0, fit2["examples"])
        if TAKE_SHOTS:
            page.evaluate(f"document.getElementById('{A_ID}').scrollIntoView()")
            page.screenshot(path=str(SHOTS / f"{name}-song-2cols.png"))
        page.evaluate("columnsSetting.toggleGlobal()")

        for scale in (0.4, 2.5):
            page.evaluate(f"setTextScale({scale})")
            _, fit3 = layout_checks(page, f"text {int(scale * 100)}%")
            check(f"text {int(scale * 100)}%: page never scrolls sideways", not fit3["pageScrollsSideways"])
        page.evaluate("setTextScale(1)")

        if TAKE_SHOTS:
            page.evaluate("scrollTo(0, 0)")
            page.screenshot(path=str(SHOTS / f"{name}-top.png"))
            page.evaluate(f"document.getElementById('{A_ID}').scrollIntoView()")
            page.screenshot(path=str(SHOTS / f"{name}-song.png"))

        bar = page.evaluate("""() => {
            const bar = document.querySelector('.topbar');
            return { overflow: bar.scrollWidth > bar.clientWidth,
                     search: document.querySelector('.topbar .search input').getBoundingClientRect().width,
                     autoscrollVisible: !!document.querySelector('.autoscroll').offsetParent };
        }""")
        check(f"top bar fits: search {bar['search']:.0f}px wide, autoscroll visible",
              not bar["overflow"] and bar["search"] >= 90 and bar["autoscrollVisible"], bar)
        if TAKE_SHOTS:
            page.screenshot(path=str(SHOTS / f"{name}-topbar.png"), clip={"x": 0, "y": 0, "width": opts["viewport"]["width"], "height": 70})

        if device == "phone":
            skipped_song_checks(context)
            melody_checks(page)
            formula_checks(page, context)
            session_checks(page, name)
            persistence_checks(page)
            autoscroll_checks(page)
            t = page.evaluate("transposeReport()")
            check(f"transpose x11: {t['checked']} chord positions; {t['moved']} shifted only where "
                  f"chords are 1 space apart; 0 moved needlessly",
                  t["unjustified"] == 0, t["unjustifiedExamples"])
            check("transpose back to 0 restores every line exactly", t["restored"])
            ui_checks(page, context, name)

        check("no JavaScript errors", not errors, errors)
        context.close()
        tutorial_checks(browser, opts, name)
    browser.close()


def tutorial_checks(browser, opts, name):
    """First visit shows the 7-step tour; every label stays on screen and apart."""
    context = browser.new_context(**opts)  # no init script: this is a first visit
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BOOK)
    page.wait_for_timeout(500)
    tour = lambda: page.locator(".tour")  # noqa: E731
    header = lambda: page.inner_text(".tour-card h3")  # noqa: E731
    drawer_open = lambda: page.evaluate("document.body.classList.contains('drawer-open')")  # noqa: E731
    session_items = lambda: page.locator(".session-list li").count()  # noqa: E731
    check("tutorial shows on first visit (Tutorial · Paso 1/7)", tour().is_visible()
          and header().lower().startswith("tutorial · paso 1/7"), header())
    check("tutorial step 1: no Atrás", not page.is_visible('[data-action="tour-back"]'))

    vw, vh = opts["viewport"]["width"], opts["viewport"]["height"]
    for n in range(1, 8):
        page.wait_for_timeout(450)  # the menu slides in
        if TAKE_SHOTS:
            page.screenshot(path=str(SHOTS / f"{name}-tutorial-{n}.png"))
        boxes = page.evaluate("""() => [...document.querySelectorAll('.tour-chip:not([hidden]), .tour-card')].map(c => {
            const r = c.getBoundingClientRect();
            return { text: c.classList.contains('tour-card') ? 'card' : c.textContent,
                     left: r.left, top: r.top, right: r.right, bottom: r.bottom };
        })""")
        chips = [b for b in boxes if b["text"] != "card"]
        outside = [c["text"] for c in boxes if c["left"] < 0 or c["top"] < 0 or c["right"] > vw or c["bottom"] > vh]
        check(f"tutorial step {n}: card and {len(chips)} labels inside the screen", chips and not outside, outside)
        touching = [(a["text"], b["text"]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
                    if a["left"] < b["right"] and b["left"] < a["right"] and a["top"] < b["bottom"] and b["top"] < a["bottom"]]
        check(f"tutorial step {n}: labels and card don't overlap", not touching, touching)
        if n == 3:
            check("tutorial step 3: menu open with 2 example songs", drawer_open() and session_items() == 2)
            page.click('[data-action="tour-back"]')
            check("Atrás goes back to step 2 and drops the example songs",
                  header().lower().startswith("tutorial · paso 2/7") and session_items() == 0)
            page.click('[data-action="tour-next"]')
            page.wait_for_timeout(450)
        if n == 4:
            check("tutorial step 4: example songs gone, menu closed", session_items() == 0 and not drawer_open())
        if n in (5, 6, 7):
            check(f"tutorial step {n}: menu is open", drawer_open())
        page.click('[data-action="tour-next"]')

    check("Terminar ends the tutorial and closes the menu", tour().count() == 0 and not drawer_open())
    check("the example songs were never saved",
          page.evaluate("JSON.parse(prefs.get('session', '[]')).length") == 0)
    page.reload()
    page.wait_for_timeout(300)
    check("tutorial does not come back after reload", tour().count() == 0)

    page.click('[data-action="open-drawer"]')
    page.click('[data-action="start-tutorial"]')
    page.wait_for_timeout(300)
    check("Ver tutorial restarts it (menu closed)", tour().is_visible()
          and header().lower().startswith("tutorial · paso 1/7") and not drawer_open())
    page.click('[data-action="tour-next"]')
    page.click('[data-action="tour-skip"]')
    check("Saltar on step 2 ends it", tour().count() == 0)
    check("tutorial: no JavaScript errors", not errors, errors)
    context.close()


def ui_checks(page, context, name):
    meta = page.get_attribute('meta[name="viewport"]', "content")
    check("pinch-zoom allowed (no maximum-scale / user-scalable=no)",
          "maximum-scale" not in meta and "user-scalable" not in meta, meta)

    # Drawer
    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(350)
    box = page.locator("#drawer").bounding_box()
    check("menu opens inside the screen", page.evaluate("document.body.classList.contains('drawer-open')") and box["x"] >= 0)
    if TAKE_SHOTS:
        page.screenshot(path=str(SHOTS / f"{name}-drawer.png"))
    page.mouse.click(380, 400)  # backdrop, right of the drawer
    page.wait_for_timeout(350)
    check("tapping outside closes the menu", not page.evaluate("document.body.classList.contains('drawer-open')"))
    page.click('[data-action="open-drawer"]')
    page.keyboard.press("Escape")
    check("Escape closes the menu", not page.evaluate("document.body.classList.contains('drawer-open')"))

    # Folded section is unfolded when jumping into it from the menu
    page.evaluate("scrollTo(0, 0)")
    tag = page.evaluate("document.querySelector('details.tag-index[id^=\"tag-\"]').id")
    is_open = f"document.getElementById('{tag}').open"
    # Hakuna/cancionero albums start folded; pagano's language sections start open
    start = page.evaluate(is_open)
    page.click(f"#{tag} > summary")
    check("tapping a section header unfolds/folds it", page.evaluate(is_open) != start)
    if start:
        page.click(f"#{tag} > summary")  # leave it folded for the menu-link check
    else:
        page.click(f"#{tag} > summary")
        check("index section folds", not page.evaluate(is_open))
    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(350)
    page.click(f'#drawer a[href="#{tag}"]')
    page.wait_for_timeout(500)
    top = page.evaluate(f"document.getElementById('{tag}').getBoundingClientRect().top")
    check("menu link unfolds the section and shows it below the top bar",
          page.evaluate(is_open) and 50 <= top <= 120, f"top={top}")

    # Search
    page.evaluate("scrollTo(0, 0)")
    page.fill(".topbar .search input", H_SEARCH)
    n = page.locator(".topbar .search-result").count()
    check(f"accent-insensitive search shows results ({n})", n > 0)
    if TAKE_SHOTS:
        page.screenshot(path=str(SHOTS / f"{name}-search.png"))
    target = page.locator(".topbar .search-result").first.get_attribute("href")[1:]
    page.locator(".topbar .search-result").first.click()
    page.wait_for_timeout(500)
    top = page.evaluate(f"document.getElementById('{target}').getBoundingClientRect().top")
    check("picking a result jumps to the song and closes the search",
          page.locator(".topbar .search-results").is_hidden() and page.input_value(".topbar .search input") == ""
          and 50 <= top <= 120, f"top={top}")
    page.fill(".topbar .search input", "zzzzqq")
    check("no-match message", page.locator(".topbar .search-empty").is_visible())
    page.keyboard.press("Escape")

    # Per-song controls
    song = page.locator(".song").nth(1)
    song.locator('[data-action="toggle-chords"]').click()
    check("song chords toggle", song.locator(".chord-line").first.is_hidden())
    song.locator('[data-action="toggle-chords"]').click()
    song.locator('[data-action="toggle-columns"]').click()
    check("song columns toggle", song.locator(".lyrics").evaluate("e => getComputedStyle(e).columnCount") == "2")
    song.locator('[data-action="toggle-columns"]').click()
    song.locator('[data-action="transpose-up"]').click()
    song.locator('[data-action="transpose-value"], .transpose-value').first.click()
    check("tapping the transpose value resets it", song.locator(".transpose-value").inner_text() == "0")
    other = page.locator(".song").nth(2).locator(".lyrics")
    font = lambda loc: float(loc.evaluate("e => parseFloat(getComputedStyle(e).fontSize)"))  # noqa: E731
    size, other_size = font(song.locator(".lyrics")), font(other)
    song.locator('[data-action="song-text-bigger"]').click()
    check("song A+ grows only that song",
          song.locator(".song-scale-value").inner_text() == "110%"
          and font(song.locator(".lyrics")) > size and font(other) == other_size)
    song.locator('[data-action="song-text-reset"]').click()
    check("tapping the song size resets it",
          song.locator(".song-scale-value").inner_text() == "100%" and font(song.locator(".lyrics")) == size)
    song.locator('[data-action="song-text-smaller"]').click()

    # Settings: remembered after reload
    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(350)
    size_before = page.evaluate("getComputedStyle(document.querySelector('.lyrics')).fontSize")
    page.click('[data-action="text-bigger"]')
    page.click('[data-action="cycle-theme"]')
    page.click('[data-action="cycle-theme"]')
    page.click('[data-action="toggle-all-chords"]')
    page.keyboard.press("Escape")
    page.reload()
    page.add_script_tag(path=CHECKS)
    after = page.evaluate("""() => ({
        scale: document.querySelector('.text-scale-value').textContent,
        songScale: document.querySelectorAll('.song')[1].querySelector('.song-scale-value').textContent,
        theme: document.body.dataset.theme,
        chords: document.body.dataset.chords,
        bg: getComputedStyle(document.body).backgroundColor,
        size: getComputedStyle(document.querySelector('.lyrics')).fontSize,
    })""")
    check(f"text size, song text size, theme and chords remembered after reload {after}",
          after["scale"] == "110%" and after["songScale"] == "90%" and after["theme"] == "dark" and after["chords"] == "hide"
          and parseFloat(after["size"]) > parseFloat(size_before))
    if TAKE_SHOTS:
        page.evaluate(f"document.getElementById('{A_ID}').scrollIntoView()")
        page.screenshot(path=str(SHOTS / f"{name}-dark.png"))
    page.evaluate("localStorage.clear()")

    # Print dialog
    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(350)
    page.click('[data-action="open-print"]')
    check("print dialog opens and menu closes",
          page.evaluate("document.getElementById('print-dialog').open")
          and not page.evaluate("document.body.classList.contains('drawer-open')"))
    page.click('#print-dialog button[value="cancel"]')
    check("print dialog cancels", not page.evaluate("document.getElementById('print-dialog').open"))


def autoscroll_checks(page):
    toggle = '[data-action="toggle-autoscroll"]'
    speed = lambda: page.inner_text(".autoscroll-speed")  # noqa: E731
    scroll_y = lambda: page.evaluate("scrollY")  # noqa: E731

    # Autoscroll stops at the end of a song, so these checks run inside a long one.
    # Songs are laid out first: skipped (off-screen) songs report a 900px estimate.
    long_id = page.evaluate("""() => {
        const songs = [...document.querySelectorAll('.song')];
        songs.forEach((s) => { s.style.contentVisibility = 'visible'; });
        const song = songs.find((s) => s.getBoundingClientRect().height > innerHeight + 800);
        songs.forEach((s) => { s.style.contentVisibility = ''; });
        return song.id;
    }""")
    top = lambda: page.evaluate(f"Math.round(scrollY + document.getElementById('{long_id}').getBoundingClientRect().top)")  # noqa: E731
    page.evaluate(f"scrollTo(0, {top()})")
    start_y = scroll_y()
    check("autoscroll shows default speed 6 and ▶", speed() == "6" and page.inner_text(toggle) == "▶")

    page.click(toggle)
    page.wait_for_timeout(1000)
    moved_slow = scroll_y() - start_y
    check(f"autoscroll starts (moved {moved_slow:.0f}px in 1s at speed 6) and shows ⏸",
          10 <= moved_slow <= 30 and page.inner_text(toggle) == "⏸")

    for _ in range(3):
        page.click('[data-action="autoscroll-faster"]')
    y = scroll_y()
    page.wait_for_timeout(1000)
    moved_fast = scroll_y() - y
    check(f"faster: speed 9 moves ~1.5x ({moved_fast:.0f}px/s)", speed() == "9" and moved_fast > moved_slow * 1.3)

    for _ in range(12):
        page.click('[data-action="autoscroll-slower"]')
    for _ in range(12):
        page.click('[data-action="autoscroll-faster"]')
    check("speed stays within 1..10", speed() == "10")
    for _ in range(6):
        page.click('[data-action="autoscroll-slower"]')  # 10 -> 4

    jump = top() + 200  # a manual scroll / jump while running, within the long song
    page.evaluate(f"scrollTo(0, {jump})")
    page.wait_for_timeout(500)
    y = scroll_y()
    check(f"continues from a manual scroll position ({y - jump:.0f}px past it)", jump < y < jump + 40)

    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(300)
    y = scroll_y()
    page.wait_for_timeout(600)
    check("pauses while the menu is open", abs(scroll_y() - y) < 1)
    page.keyboard.press("Escape")
    page.wait_for_timeout(600)
    check("resumes after closing the menu", scroll_y() > y + 3)

    page.click(toggle)
    y = scroll_y()
    page.wait_for_timeout(600)
    check("stop stops scrolling", abs(scroll_y() - y) < 1 and page.inner_text(toggle) == "▶")

    page.reload()
    page.add_script_tag(path=CHECKS)
    check("speed remembered after reload", speed() == "4")

    # Stops where the song cut off at the bottom of the screen ends; ▶ again goes on.
    cut = page.evaluate("""() => {
        const song = [...document.querySelectorAll('.song')]
            .find((s) => s.getBoundingClientRect().height > innerHeight * 1.2);
        if (!song) return null;
        scrollTo(0, scrollY + song.getBoundingClientRect().top);
        return song.id;
    }""")
    if cut:
        page.evaluate("localStorage.setItem(BOOK.storagePrefix + 'autoscrollSpeed', 10)")
        page.reload()
        page.add_script_tag(path=CHECKS)
        page.evaluate(f"scrollTo(0, scrollY + document.getElementById('{cut}').getBoundingClientRect().top)")
        page.click(toggle)
        page.wait_for_function(f"document.querySelector('{toggle}').textContent === '▶'", timeout=60000)
        gap = page.evaluate(f"document.getElementById('{cut}').getBoundingClientRect().bottom - innerHeight")
        check(f"stops at the end of the song ({gap:.1f}px from the screen bottom)", abs(gap) <= 2)
        y = scroll_y()
        page.click(toggle)
        page.wait_for_timeout(500)
        check("▶ again goes on into the next song", scroll_y() > y + 5)
        page.click(toggle)

    # Twice: the first jump lays out the last songs (skipped till then), which
    # changes the page height and can leave the view a few hundred px from the end.
    for _ in range(2):
        page.evaluate("scrollTo(0, document.documentElement.scrollHeight - innerHeight - 30)")
        page.wait_for_timeout(300)
    page.click(toggle)
    page.wait_for_timeout(2500)
    check("stops by itself at the end of the page", page.inner_text(toggle) == "▶")
    page.evaluate("localStorage.clear()")
    page.evaluate("scrollTo(0, 0)")


def session_checks(page, name):
    def titles():
        return page.eval_on_selector_all(".session-list a", "els => els.map(e => e.textContent)")

    def open_menu():
        if not page.evaluate("document.body.classList.contains('drawer-open')"):
            page.click('[data-action="open-drawer"]')
            page.wait_for_timeout(350)

    open_menu()
    first_in_menu = page.evaluate("document.querySelector('#drawer > :not(.drawer-header)').id")
    check("Sing Session is the first item in the menu", first_in_menu == "session")
    check("empty session shows the 'add songs' message",
          page.locator(".session-empty").is_visible() and titles() == []
          and page.locator('[data-action="session-clear"]').is_hidden())

    # Add from the session's own search: stays in the menu, box ready for the next song
    page.fill(".session-search input", H_SEARCH)
    page.locator(".session-search .search-result").first.click()
    check("adding from session search keeps the menu open and clears the box",
          page.evaluate("document.body.classList.contains('drawer-open')")
          and page.input_value(".session-search input") == ""
          and titles() == [H_T], titles())
    page.fill(".session-search input", H_SEARCH)
    page.locator(".session-search .search-result").first.click()
    check("the same song is never added twice", len(titles()) == 1)
    page.keyboard.press("Escape")  # clears the session search box only
    page.keyboard.press("Escape")  # closes the menu

    # Add from the song's own button
    # By id, not position: new songs change positions.
    for song_id in (A_ID, B_ID):
        page.locator(f"#{song_id}").locator('[data-action="session-toggle"]').click()
    button = page.locator("#" + A_ID).locator('[data-action="session-toggle"]')
    check("song button shows ✓ In session", button.inner_text() == "✓ In session")
    open_menu()
    check(f"session count and order {titles()}", page.inner_text(".session-count") == "(3)"
          and titles() == [H_T, A_T, B_T])
    if TAKE_SHOTS:
        page.screenshot(path=str(SHOTS / f"{name}-session.png"))

    slides_checks(page, name)
    open_menu()  # creating the slides closed it

    # Reorder by dragging the handle
    rows = page.locator(".session-list li")
    handles = page.locator(".session-list .session-handle")

    def center(locator):
        box = locator.bounding_box()
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def mouse_drag(handle_index, to_y, shot=None):
        x, y = center(handles.nth(handle_index))
        page.mouse.move(x, y)
        page.mouse.down()
        steps = 12
        for s in range(1, steps + 1):
            page.mouse.move(x, y + (to_y - y) * s / steps)
        page.wait_for_timeout(200)
        if shot and TAKE_SHOTS:
            page.screenshot(path=str(SHOTS / shot))
        page.mouse.up()
        page.wait_for_timeout(100)

    _, row1_y = center(rows.nth(1))
    mouse_drag(0, row1_y + 12, shot=f"{name}-session-dragging.png")
    check("drag first song below the second", titles() == [A_T, H_T, B_T], titles())
    top_y = rows.nth(0).bounding_box()["y"] + 4
    mouse_drag(2, top_y)
    check("drag last song to the top", titles() == [B_T, A_T, H_T], titles())
    x, y = center(handles.nth(1))
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.up()
    check("a tap on the handle without moving changes nothing",
          titles() == [B_T, A_T, H_T], titles())

    handles.nth(0).focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    check("keyboard ↓ on the handle moves the song (focus follows it)",
          titles() == [A_T, H_T, B_T], titles())

    if name.startswith("chromium"):
        # Real touch input (Chrome's touch pipeline honours touch-action).
        cdp = page.context.new_cdp_session(page)

        def touch(kind, x, y):
            points = [] if kind == "touchEnd" else [{"x": x, "y": y}]
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

        def touch_drag(x, y, to_y):
            touch("touchStart", x, y)
            for s in range(1, 16):
                touch("touchMove", x, y + (to_y - y) * s / 15)
            page.wait_for_timeout(150)
            touch("touchEnd", x, to_y)
            page.wait_for_timeout(150)

        x, y = center(handles.nth(0))
        last_bottom = rows.nth(2).bounding_box()
        touch_drag(x, y, last_bottom["y"] + last_bottom["height"] - 4)
        check("finger drag on the handle moves a song to the end",
              titles() == [H_T, B_T, A_T], titles())

        x, y = center(page.locator(".session-list a").nth(0))
        touch_drag(x, y, y + 120)
        check("a finger swipe on a title does not reorder",
              titles() == [H_T, B_T, A_T], titles())

    # Long session: holding a drag at the menu's bottom edge scrolls the menu
    if page.locator(".song").count() >= 40:  # small books can't make a long session
        saved = page.evaluate("[...session]")
        page.evaluate("""() => setSession([...document.querySelectorAll('.song')].slice(20, 40).map(s => s.id))""")
        page.evaluate("document.getElementById('drawer').scrollTop = 0")
        first = titles()[0]
        x, y = center(handles.nth(0))
        page.mouse.move(x, y)
        page.mouse.down()
        bottom = page.viewport_size["height"] - 10
        for s in range(1, 11):
            page.mouse.move(x, y + (bottom - y) * s / 10)
        page.wait_for_timeout(1500)
        scrolled = page.evaluate("document.getElementById('drawer').scrollTop")
        page.mouse.up()
        position = titles().index(first)
        check(f"dragging at the menu's edge scrolls it ({scrolled:.0f}px) and drops further down (position {position + 1}/20)",
              scrolled > 100 and position >= 10)
        page.evaluate(f"setSession({saved})".replace("'", '"'))
        page.evaluate("document.getElementById('drawer').scrollTop = 0")

    # Remove (✕ and the song's toggle)
    page.locator(f'.session-list li:has(a:text-is({json.dumps(H_T, ensure_ascii=False)})) [data-action="session-remove"]').click()
    check("✕ removes a song", len(titles()) == 2 and H_T not in titles(), titles())
    page.keyboard.press("Escape")
    button.click()
    check("tapping ✓ In session removes it", button.inner_text() == "+ Session")
    other = page.locator(f".song:not(#{A_ID}):not(#{B_ID}):not(#{H_ID})").last
    other.locator('[data-action="session-toggle"]').click()

    # Remembered after reload
    open_menu()
    before = titles()
    reload(page)
    open_menu()
    check(f"session remembered after reload {titles()}", titles() == before and len(before) == 2)

    # Jump to a session song
    target = page.locator(".session-list a").first.get_attribute("href")[1:]
    page.locator(".session-list a").first.click()
    page.wait_for_timeout(500)
    top = page.evaluate(f"document.getElementById('{target}').getBoundingClientRect().top")
    check("tapping a session song closes the menu and shows the song",
          not page.evaluate("document.body.classList.contains('drawer-open')") and 50 <= top <= 120, f"top={top}")

    # Clear (asks for confirmation)
    open_menu()
    page.once("dialog", lambda d: d.dismiss())
    page.click('[data-action="session-clear"]')
    check("cancelling the confirmation keeps the session", len(titles()) == 2)
    page.once("dialog", lambda d: d.accept())
    page.click('[data-action="session-clear"]')
    check("clear session empties it", titles() == [] and page.locator(".session-empty").is_visible())
    reload(page)
    check("cleared session stays empty after reload",
          page.evaluate(f"localStorage.getItem('{KEY}session')") == "[]")

    # Shared link replaces the session only, opens the menu, jumps to the first song.
    ids = page.evaluate("[...document.querySelectorAll('.song')].slice(1, 3).map(s => s.id)")
    page.evaluate(f"localStorage.setItem('{KEY}songs', '{{\"{ids[0]}\": {{\"transpose\": 2}}}}')")
    page.goto(page.url.split("#")[0].split("?")[0] + "?session=" + ",".join(ids) + ",missing")
    page.wait_for_timeout(500)  # the jump (and the #id it writes) comes after the songs are laid out
    check("shared link replaces the session (unknown ids dropped)",
          page.evaluate(f"localStorage.getItem('{KEY}session')") == json.dumps(ids, separators=(",", ":")))
    check("shared link keeps song changes", "transpose" in page.evaluate(f"localStorage.getItem('{KEY}songs')"))
    check("shared link opens the menu and jumps to the first song",
          page.locator("#drawer").is_visible() and page.url.endswith("#" + ids[0]) and "?" not in page.url)

    # Liturgia de las Horas "+ default session" replaces the session and opens the menu without unfolding the hour.
    if page.locator(".horas-session").count() > 0:
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
        page.evaluate("""() => {
            document.getElementById("session").open = false;
            const btn = document.querySelector(".horas-session");
            const hour = btn.closest("details");
            hour.open = false;
            for (let el = hour.parentElement; el; el = el.parentElement) {
                if (el.tagName === "DETAILS") el.open = true;
            }
            btn.scrollIntoView({block: "center"});
        }""")
        btn = page.locator(".horas-session").first
        expected = btn.get_attribute("data-songs").split(",")
        btn.click()
        page.wait_for_timeout(350)
        hour_open = page.evaluate("document.querySelector('.horas-session').closest('details').open")
        loaded = page.eval_on_selector_all(".session-list a", "els => els.map(e => e.getAttribute('href').slice(1))")
        stored = page.evaluate(f"localStorage.getItem('{KEY}session')")
        check("horas '+ default session' keeps its hour folded", not hour_open)
        check("horas '+ default session' opens the menu and #session",
              page.evaluate("document.body.classList.contains('drawer-open') && document.getElementById('session').open"))
        check("horas '+ default session' replaces the session with data-songs in order",
              loaded == expected and stored == json.dumps(expected, separators=(",", ":")),
              f"loaded={loaded} stored={stored} expected={expected}")

    page.evaluate("localStorage.clear()")
    page.goto(page.url.split("#")[0])
    page.add_script_tag(path=CHECKS)


def slides_checks(page, name):
    """"Create session PPT" with the 3 session songs: lyrics only, every slide fits."""
    page.evaluate("window.print = () => {}")
    page.click('[data-action="session-slides"]')
    page.emulate_media(media="print")  # the slides are display: none on screen
    found = page.evaluate("""() => {
        const slides = [...document.querySelectorAll('.slides .slide')];
        return {
            count: slides.length,
            chords: document.querySelectorAll('.slides .chord, .slides .chord-line').length,
            unfit: slides.filter(s => s.scrollWidth > s.clientWidth || s.scrollHeight > s.clientHeight).length,
            small: slides.filter(s => !s.classList.contains('slide-title') && parseFloat(s.style.fontSize) < SLIDE_MIN - 0.01).length,
            min: SLIDE_MIN,
        };
    }""")
    check(f"session slides: a title and lyrics per song ({found['count']} slides)", found["count"] >= 4)
    check("session slides have no chords", found["chords"] == 0)
    check("every slide fits its page", found["unfit"] == 0, found)
    check(f"lyric slides use at least {found['min']:.1f}px text", found["small"] == 0, found)
    if name.startswith("chromium"):
        from io import BytesIO

        from pypdf import PdfReader
        pdf = PdfReader(BytesIO(page.pdf(prefer_css_page_size=True)))
        size = (float(pdf.pages[0].mediabox.width), float(pdf.pages[0].mediabox.height))
        check(f"session slides PDF: one letter-landscape page per slide ({len(pdf.pages)} pages, {size})",
              len(pdf.pages) == found["count"] and size == (792, 612))
    page.emulate_media(media="null")
    page.evaluate("window.dispatchEvent(new Event('afterprint'))")
    check("slides are removed after printing", page.evaluate(
        "!document.querySelector('.slides') && !document.getElementById('slides-page') && !('slides' in document.body.dataset)"))


def reload(page):
    page.reload()
    page.add_script_tag(path=CHECKS)


def persistence_checks(page):
    abba = "#" + page.evaluate("document.querySelector('.song .chord-line').closest('.song').id")
    second = page.locator(".song:has(.chord-line)").nth(1)  # first chorded song after Abba; books may start with text-only songs
    third = page.locator(".song").nth(2)
    first_chord = lambda: page.inner_text(f"{abba} .chord-line")  # noqa: E731
    original_chord = first_chord()

    for _ in range(3):
        page.click(f'{abba} [data-action="transpose-up"]')
    transposed_chord = first_chord()
    second.locator('[data-action="toggle-chords"]').click()
    third.locator('[data-action="toggle-columns"]').click()

    reload(page)
    check(f"Abba Padre still +3 after reload ({original_chord} -> {first_chord()})",
          page.inner_text(f"{abba} .transpose-value") == "+3" and first_chord() == transposed_chord
          and transposed_chord != original_chord)
    check("per-song hidden chords remembered", second.locator(".chord-line").first.is_hidden())
    check("per-song 2 columns remembered",
          third.locator(".lyrics").evaluate("e => getComputedStyle(e).columnCount") == "2")
    a = page.evaluate("alignmentReport()")
    check("restored transposition keeps every chord aligned", a["bad"] == 0, a["examples"])

    # A book-wide chords toggle clears the per-song override, also after reload.
    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(350)
    page.click('[data-action="toggle-all-chords"]')
    page.click('[data-action="toggle-all-chords"]')
    page.keyboard.press("Escape")
    reload(page)
    check("book-wide chords toggle clears the saved per-song override",
          second.locator(".chord-line").first.is_visible())

    page.click('[data-action="open-drawer"]')
    page.wait_for_timeout(350)
    page.click('[data-action="reset-songs"]')
    page.keyboard.press("Escape")
    check("reset puts songs back immediately",
          page.inner_text(f"{abba} .transpose-value") == "0" and first_chord() == original_chord
          and third.locator(".lyrics").evaluate("e => getComputedStyle(e).columnCount") != "2")
    reload(page)
    saved = page.evaluate(f"localStorage.getItem('{KEY}songs')")
    check(f"reset is remembered after reload (saved: {saved})",
          page.inner_text(f"{abba} .transpose-value") == "0" and saved == "{}")
    page.evaluate("localStorage.clear()")
    reload(page)


def melody_checks(page):
    """Books with `melody:` songs: staff, tab under each note, transposition."""
    song = page.locator(".song:has(.melody)").first
    if not song.count():
        return
    song.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    report = """s => ({
        notes: [...s.querySelectorAll('.abcjs-note')].map(n => { const b = n.getBoundingClientRect(); return b.x + b.width / 2; }),
        frets: [...s.querySelectorAll('.melody-tab text:not(.melody-tab-label)')].map(t => [t.textContent, t.getBoundingClientRect().x + t.getBoundingClientRect().width / 2]),
        chords: [...s.querySelectorAll('.abcjs-chord')].map(c => c.textContent).join(' '),
        width: s.querySelector('.melody').getBoundingClientRect().width, songWidth: s.clientWidth })"""
    read = lambda: song.evaluate(report)  # noqa: E731
    before = read()
    check(f"melody: staff with {len(before['notes'])} notes and a fret under each",
          before["notes"] and len(before["frets"]) == len(before["notes"])
          and all(abs(x - n) < 3 for (_, x), n in zip(before["frets"], before["notes"])), before)
    check("melody fits the song width", before["width"] <= before["songWidth"], before)
    song.locator('[data-action="transpose-up"]').click()
    song.locator('[data-action="transpose-up"]').click()
    after = read()
    check(f"melody +2: frets and chords change ({before['chords']} -> {after['chords']})",
          after["chords"] != before["chords"] and [f for f, _ in after["frets"]] != [f for f, _ in before["frets"]], after)
    song.locator('[data-action="transpose-reset"]').click()
    check("melody back to 0", read()["chords"] == before["chords"])
    # below the nut: next lower string (e0 -1 -> B4, B0 -1 -> G3, G1 -3 -> D3), octave up only on low E
    moves = page.evaluate("[[0,1,-1],[0,2,-1],[1,3,-3],[0,6,-1],[2,1,-12]].map(a => shiftFret(...a))")
    check(f"tab frets below the nut move string: {moves}",
          moves == [[4, 2], [3, 3], [3, 4], [11, 6], [4, 4]], moves)


def formula_checks(page, context):
    """Books with psalm fórmulas (formula.js): pick by search, transpose with the
    psalm, remembered, shown in the session and carried by a shared link."""
    psalm = page.locator(".song:has(.formula-pick)").first
    if not psalm.count():
        return
    psalm_id = psalm.get_attribute("id")
    psalm.scroll_into_view_if_needed()
    psalm.locator(".formula-pick").click()
    dialog = page.locator(".formula-dialog")
    dialog.locator("input").fill("glorioso")
    visible = dialog.locator(".formula-options button:visible")
    check(f"fórmula search 'glorioso': {visible.count()} match", visible.count() == 1)
    formula_id = visible.first.get_attribute("data-formula")
    dialog.locator("input").press("Enter")
    page.wait_for_timeout(400)
    box = psalm.locator(".psalm-formula")
    chords = lambda loc: loc.locator(".chord-line").first.text_content()  # noqa: E731
    own = page.locator(f"#{formula_id}")
    check("fórmula picked: dialog closed, staff + tab drawn, same chords as the fórmula",
          not dialog.is_visible() and box.locator(".melody svg.melody-tab").count() == 1
          and chords(box) == chords(own), psalm.locator(".formula-pick").text_content())
    own_lines = psalm.locator(":scope > .lyrics .chord-line")
    check(f"semitono de 2 writes chords over the psalm: {own_lines.count()} lines", own_lines.count() > 0)
    # the user's examples: flexa on line 1 / line 3 by punctuation; chords over first and last words
    rules = page.evaluate("""() => [
        semitono2Plan(["Aunque uno viva setenta años,", "y el más robusto hasta ochenta,",
            "la mayor parte son fatiga inútil.", "porque pasan aprisa y vuelan", "Ten compasión de tus siervos"], true),
        semitono2Plan(["Tú reduces el hombre a polvo,", "diciendo: «Retornad, hijos de Adán.»",
            "Mil años en tu presencia", "son un ayer, que pasó;", "una vigilia nocturna."], true),
        ...[["!", ";", ";", "."], [":", "!", ";", ";", "."], [",", ":", ";", ";", "."],
            [",", "!", ":", ";", "."], [",", "!", ";", ":", "."], [",", "!", ";", ".", ":"]].map((ends) =>
            semitono2Plan((ends.length === 4 ? [","].concat(ends) : ends).map((e, i) =>
                ["¡Señor, he oído tu fama", "me ha impresionado tu obra", "En medio de los años, realízala",
                 "en medio de los años, manifiéstala", "en el terremoto acuérdate de la misericordia"][i] + e), true)),
        semitono2Plan(["a", "b", "c", "d"], true), semitono2Plan(["a"], true),
        chordLineText("Señor, tú has sido nuestro refugio", ["A", "D", "Em"]),
        chordLineText("y él es excelso.", ["Em", "Bm", "(B7)"]),
        versePlan(["a", "b", "c"], {size: 4})]""")
    check(f"semitono rules: {rules}", rules == [
        ["flexa", 0, 1, 0, 1], [0, 1, "flexa", 0, 1], *[[0, 1, "flexa", 0, 1]] * 6, [0, 1, 0, 1], None,
        "A".ljust(19) + "D".ljust(8) + "Em", "Em      Bm (B7)", None])
    # chords placed by the melody (docs/semitonos.md): last stressed syllable, llana/aguda/esdrújula
    spots = page.evaluate("""() => { const s = (abc) => chordSpots(abc);
        const alegre5 = s('"D"F4 G A "G"B2 | "A"E4 A G "D"F2 || "D"F4 "A"E'), narr = s('"F"A4 "C"E2 "Dm"F2 | "Bb"F4 "C"E D "C7"C2');
        return [narr.bars.map((b) => b.map((x) => x.from[0] + x.k).join(" ")),
            s('"F#m"A4 (3F/"G"G/F/ "A"E "D"D2').bars[0].map((x) => x.from[0] + x.k).join(" "),
            chordLineText("Como busca la cierva", ["D", "G"], alegre5.bars[0]),
            chordLineText("corrientes de agua,", ["A", "D"], alegre5.bars[1]),
            chordLineText("tiene sed de Dios,", ["D", "G"], alegre5.bars[0]),
            chordLineText("y alzaré las manos invocándote.", ["F", "C", "Dm"], narr.bars[0])]; }""")
    check(f"semitono chords by melody: {spots}", spots == [
        ["s0 a1 a0", "s0 a2 a0"], "s0 a2 a1 a0", "D".ljust(14) + "G", "A".ljust(14) + "D",
        "D".ljust(13) + "G", "F".ljust(21) + "C Dm"])
    # the psalm's own exceptions (song field `semitono`, data-semitono): a scratch 6-line psalm with
    # a de 4 join override (rule 1 1 2 2 3 4 -> 1 2 3 3 4 4) and a stress override on its last line
    exceptions = page.evaluate("""() => {
        const psalm = document.createElement("div");
        psalm.innerHTML = '<div class="lyrics"><div class="verse">' + ["Uno dos tres.", "cuatro cinco.", "seis siete,",
            "ocho nueve.", "diez once.", "doce trece y catorce."].map((l) => `<div class="lyric-line">${l}</div>`).join("") + "</div></div>";
        const id = [...formulaBars].find(([, f]) => f.size === 4)[0];
        const render = (ex) => { if (ex) psalm.dataset.semitono = JSON.stringify(ex); setPsalmChords(psalm, id);
            const rows = [...psalm.querySelectorAll(".verse > *")];
            return [rows.flatMap((e, i) => e.classList.contains("bar-shared") ? [i] : []).join(""),
                rows.map((e) => e.querySelector(".chord-line")?.textContent ?? "").join("/")]; };
        const rule = render(null), joins = render({bars: {"4": {"1": [0, 1, 2, 2, 3, 3]}}});
        const stress = render({bars: {"4": {"1": [0, 1, 2, 2, 3, 3]}}, stress: {"doce trece y catorce.": 1}});
        const alegre5 = chordSpots('"D"F4 G A "G"B2 | "A"E4 A G "D"F2');
        return [rule[0], joins[0], stress[1] !== joins[1],
            chordLineText("Como busca la cierva", ["D", "G"], alegre5.bars[0], {stress: {"Como busca la cierva": 3}}),
            lineSyllables("ruido", {split: {ruido: "ru-i-do"}}).map((u) => u.col).join(""),
            versePlan(["a", "b", "c"], {size: 4}, {bars: {"4": {"1": [0, 1, 1, 2]}}}, 1)]; }""")
    check(f"semitono exceptions (joins, stress, split): {exceptions}", exceptions == [
        "0123", "2345", True, "D    G", "023", None])
    # a hymn's 3-line Gloria ("Gloria al Padre, gloria al Hijo, / …") splits to fit semitono de 4
    hymn = page.locator("#song-himno_completas-tiembla_el_frio_de_los_astros")
    if hymn.count():
        lines = page.evaluate("""() => { const h = document.getElementById("song-himno_completas-tiembla_el_frio_de_los_astros");
            setFormula(h, [...formulaBars].find(([, f]) => f.size === 4)[0]);
            const n = h.querySelectorAll(":scope > .lyrics .chord-line").length; setFormula(h, null); return n; }""")
        check(f"semitono de 4 on Tiembla el frío (hymn Gloria): {lines} chord lines", lines == 20)
    psalm.locator('[data-action="transpose-up"]').click()
    page.wait_for_timeout(200)
    check(f"psalm +1 moves the fórmula's chords ({chords(own)} -> {chords(box)}), not the fórmula song's",
          chords(box) != chords(own))
    psalm.locator('[data-action="transpose-reset"]').click()
    page.evaluate(f"addToSession('{psalm_id}')")
    label = page.locator(f'.session-list li[data-song="{psalm_id}"] a').text_content()
    check(f"session shows the psalm with its fórmula: {label}", "·" in label)
    # Reloads in a second tab: the next checks expect this page as it was (WebKit
    # misses taps on far songs after a reload, while skipped songs get laid out).
    base = page.url.split("?")[0].split("#")[0]
    other_tab = context.new_page()
    other_tab.goto(base)
    other_tab.wait_for_timeout(300)
    check("fórmula remembered after reload", other_tab.locator(f"#{psalm_id} .psalm-formula .melody").count() == 1)
    other = page.locator(".formula-dialog .formula-options button").nth(1).get_attribute("data-formula")
    other_tab.goto(base + f"?session={psalm_id}~{other}")
    other_tab.wait_for_timeout(300)
    check("shared link sets the psalm's fórmula",
          other == other_tab.evaluate(f"songState.get(document.getElementById('{psalm_id}'), 'formula')"))
    other_tab.close()
    psalm.locator(".formula-pick").click()
    page.locator(".formula-dialog button[data-formula='']").click()
    check("'No fórmula' clears it, and the psalm's chords",
          psalm.locator(".psalm-formula").inner_html() == "" and own_lines.count() == 0)
    page.evaluate(f"removeFromSession('{psalm_id}')")


def parseFloat(value):
    return float(str(value).replace("px", ""))


with sync_playwright() as p:
    run("chromium", p.chromium)
    run("webkit", p.webkit)

print(f"\n{len(passes)} passed, {len(failures)} failed")
print("FAILURES:", json.dumps(failures, ensure_ascii=False) if failures else "none")
