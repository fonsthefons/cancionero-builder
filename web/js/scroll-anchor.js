// Keep what's on screen still while songs above it change height.
//
// Off-screen songs are skipped by the browser (content-visibility in
// styles.css) and get their real height only when scrolled near, or when the
// text size changes. Browsers' own scroll anchoring should hide that, but
// Safari's jumps a screen away, and Chromium's drifts about a screen on A+
// among short songs with staffs (the liturgia fórmulas), so it is turned off
// and done here instead.

document.documentElement.style.overflowAnchor = "none";
const songHeights = new WeakMap();
let lastScrollY = scrollY;
let lastHeight = 0;
let jumpAt = -Infinity;
let draggingUntil = 0;
addEventListener("scroll", () => {
    // Not when the page got shorter under the view (WebKit sends that before the observer).
    const height = document.documentElement.scrollHeight;
    if (height >= lastHeight || scrollY < height - innerHeight - 1) {
        // Jumps of over a screen back to back: the scrollbar is being dragged. Moving the
        // page then fights the drag (iOS stops it), so leave it alone. One jump (a link) is not.
        if (Math.abs(scrollY - lastScrollY) > innerHeight) {
            const now = performance.now();
            if (now - jumpAt < 200) draggingUntil = now + 200;
            jumpAt = now;
        }
        lastScrollY = scrollY;
    }
    lastHeight = height;
}, { passive: true });

const songResizes = new ResizeObserver((entries) => {
    // When the page gets much shorter (2 columns), the browser has already pulled
    // the view up to the page's new end: work from where the reader was. Only then,
    // as during an iPhone fling scrollY runs ahead of the last scroll event.
    const atEnd = scrollY >= document.documentElement.scrollHeight - innerHeight - 1;
    const base = atEnd ? lastScrollY : scrollY;
    let shift = 0;
    let moved = 0; // how far earlier songs of this batch moved this one (entries are in page order)
    entries.sort((a, b) => a.target.style.order - b.target.style.order); // screen order in one-song.js
    for (const entry of entries) {
        const height = entry.borderBoxSize[0].blockSize;
        const old = songHeights.get(entry.target);
        songHeights.set(entry.target, height);
        if (!old || !height) continue; // first seen, or appearing / disappearing (one-song.js)
        // Songs that ended above the middle of the screen (before resizing) push the rest down.
        const top = entry.target.getBoundingClientRect().top + scrollY - base - moved;
        if (top < 0 && top + old < window.innerHeight / 2) shift += height - old;
        moved += height - old;
    }
    if (performance.now() < draggingUntil) return;
    if (shift || base !== scrollY) {
        window.scrollTo(0, base + shift);
        lastScrollY = scrollY; // our own move is not a jump
    }
});

document.querySelectorAll(".song").forEach((song) => songResizes.observe(song));
