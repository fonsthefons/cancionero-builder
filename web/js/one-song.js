// One-song view (book.yaml one_song_view: true; this file is only added then, last).
// The contents stay on top; under them only the Sing Session's songs, in session order,
// after the last tapped song if it isn't one of them. Every other song stays in the page but
// display:none, so the page is short (iOS Safari crashes scrolling to the top of a
// very tall page) and the other scripts still find it. Printing shows them all.
(() => {
    const main = document.querySelector("main.songs");
    // Flex `order`, not moving elements: the book's own order stays for printing and search.
    // Shown songs are few: lay them out fully, so their height is real from the start.
    document.head.append(Object.assign(document.createElement("style"), { textContent: `@media screen {
        main.songs { display: flex; flex-direction: column; row-gap: 24px; padding: 24px 0; }
        /* Room below, so even a short song can reach the top of the screen and stay there. */
        main.songs:has(> .open) { min-height: 100vh; }
        main.songs > .song { margin: 0; flex: none; }
        main.songs > .song:not(.open) { display: none; }
        main.songs > .song.open { content-visibility: visible; }
    }` }));
    const isSong = (id) => Boolean(document.getElementById(id)?.matches("main.songs > .song"));
    const onScreen = () => [...main.querySelectorAll(":scope > .open")].sort((a, b) => a.style.order - b.style.order);
    let picked = null; // the last tapped song: first, unless the session has it
    let tourSong = null; // the tutorial's example song, while its step shows
    let pressed = null; // the song whose Session button is being handled

    // The song to keep still and where it is: the pressed one, else the one a third down the
    // screen (none: the reader is on the contents). Page positions, not screen ones, and read
    // before setSession: WebKit can shift scrollY by itself while the session is redrawn.
    function hold() {
        const line = innerHeight / 3;
        const song = pressed ?? onScreen().find((other) => {
            const box = other.getBoundingClientRect();
            return box.bottom > line && box.top <= line + 24; // 24: the gap between songs
        });
        return song && { song, y: scrollY, top: song.offsetTop };
    }

    function show(from = hold()) {
        const first = session.includes(picked) ? null : picked;
        const want = [...new Set([tourSong, first, ...session].filter(Boolean))].map((id) => document.getElementById(id));
        onScreen().forEach((song) => song.classList.remove("open"));
        want.forEach((song, i) => {
            song.classList.add("open");
            song.style.order = i;
        });
        if (want.includes(from?.song)) scrollTo({ top: from.y + from.song.offsetTop - from.top, behavior: "instant" });
        lastScrollY = scrollY; // scroll-anchor.js: our own move, not the reader's
    }

    function open(hash, scroll = true) { // scroll false: only show the song
        const id = decodeURIComponent(hash.slice(1));
        if (!isSong(id)) return;
        picked = id;
        show();
        if (!scroll) return;
        document.getElementById(id).scrollIntoView();
        lastScrollY = scrollY;
    }

    // Clicks as well as hashchange: a link to the current #hash changes nothing.
    document.addEventListener("click", (event) => {
        const link = event.target.closest('a[href^="#"]');
        if (!link || event.metaKey || event.ctrlKey) return;
        // Before open() moves the page: going back returns here, not to the previous song.
        history.replaceState({ y: scrollY }, "");
        open(link.hash);
    });
    history.scrollRestoration = "manual"; // the browser would save the spot after open() moved
    addEventListener("popstate", ({ state }) => {
        if (state?.y === undefined) return;
        open(location.hash, false);
        // Later: WebKit jumps to the #hash after popstate, even with manual restoration.
        setTimeout(() => {
            scrollTo({ top: state.y, behavior: "instant" });
            lastScrollY = scrollY;
        });
    });
    addEventListener("hashchange", () => {
        if (history.state?.y === undefined) open(location.hash); // else back/forward: popstate did it
    });

    // The session changed (session.js and session-drag.js call setSession).
    const set = setSession;
    window.setSession = (ids) => {
        const from = hold();
        set(ids);
        show(from);
    };

    // A song's own Session button: that song is being read. Removed, it becomes the tapped one.
    const toggle = actionHandlers["session-toggle"];
    onAction("session-toggle", (button, song, event) => {
        pressed = song;
        if (session.includes(song.id)) {
            picked = song.id;
            show();
        }
        toggle(button, song, event);
        pressed = null;
    });

    // autoscroll.js takes the first cut-off song in book order: take it in screen order.
    window.songAtScreenBottom = () => onScreen().find((song) => song.getBoundingClientRect().bottom > innerHeight + 2) ?? null;

    // The tutorial's "En cada canción" step boxes a song's controls: show that song.
    const step = TOUR_STEPS[1];
    const before = step.before;
    step.before = () => {
        tourSong = document.querySelector(".song:has(.chord-line)").id;
        show();
        return before();
    };
    step.after = () => {
        tourSong = null;
        show();
    };

    show();
    // Under the first-visit tutorial the page stays at the top: the #hash song is shown only
    // once loaded, or the browser's own jump to the fragment would scroll to it.
    if (!tour) open(location.hash);
    else addEventListener("load", () => setTimeout(() => open(location.hash, false)));
})();
