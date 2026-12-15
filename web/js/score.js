// Choir score (piano + SATB) drawn and played with abcjs (web/vendor). Only in books with scores.
// Each `.song .score` (data-abc, render.py) gets initScore once near the screen: controls + staves.
// Sound: the same organ tones as melody.js, one track per voice, so any parts can be muted.
// The song's transpose (data-transpose, transpose.js) shifts the drawing and the sound.

const SCORE_ORGAN = [[1, 0.5], [2, 0.3], [4, 0.12], [3, 0.08]]; // harmonic, level
let scoreAudio = null;
let scorePlaying = null; // pause() of the score playing now: only one plays at a time
const scoreRefreshers = new WeakMap(); // .score -> redraw for the song's transpose
const scoreRedraws = new Set(); // every drawn score's draw(), for the one resize listener
let scoreWidth = innerWidth;
addEventListener("resize", () => {
    if (innerWidth === scoreWidth) return; // height-only (phone toolbars): nothing to re-wrap
    scoreWidth = innerWidth;
    scoreRedraws.forEach((draw) => draw());
});

// Parts from the V: lines: a voice with an empty name belongs to the part before it.
// The `chords` voice (chord symbols, importer/mscz.py) is no part: it goes with the top staff.
function scoreParts(abc) {
    const parts = [];
    for (const [, id, rest] of abc.matchAll(/^V:(\S+)(.*)$/gm)) {
        if (id === "chords") continue;
        const name = rest.match(/name="([^"]*)"/)?.[1].trim();
        if (name || !parts.length) parts.push({ name: name || id, voices: [id] });
        else parts.at(-1).voices.push(id);
    }
    return parts;
}

// Keep only the shown voices in the %%score line (groups left empty are dropped);
// the chord symbols go last on the first shown staff, so its voices keep their stems.
function scoreLayout(abc, shown) {
    // The title and author are shown by the page; numbered verses under one held note make a bar wider than the screen (they stay in the Text).
    abc = abc.replace(/^[CT]:.*\n/gm, "").replace(/^w:\s*\d+\..*\n?/gm, "");
    const line = abc.match(/^%%score (.*)$/m);
    if (!line) return abc;
    let layout = line[1].replace(/[^\s(){}[\]|]+/g, (id) => (id !== "chords" && shown.has(id) ? id : ""));
    for (let before = ""; before !== layout;) {
        before = layout;
        layout = layout.replace(/[({[]\s*[)}\]]/g, "").replace(/\|\s*(?=[)}\]|])/g, "")
            .replace(/([({[])\s*\|/g, "$1").replace(/^\s*\|/, "").replace(/\|\s*$/, "");
    }
    if (/^V:chords\b/m.test(abc)) {
        layout = layout.replace(/\(([^)]*)\)|[^\s(){}[\]|]+/, (staff, voices) => `(${(voices ?? staff).trim()} chords)`);
    }
    // abcjs still draws voices left out of %%score, so cut their header line and music too
    const hidden = [...abc.matchAll(/^V:(\S+)/gm)].map((m) => m[1]).filter((id) => id !== "chords" && !shown.has(id));
    let cut = abc.replace(line[0], `%%score ${layout.trim()}`);
    for (const id of hidden) {
        cut = cut.replace(new RegExp(`^V:${id}\\b.*\\n`, "m"), "")
            .replace(new RegExp(`^\\[V:${id}\\][^]*?(?=^\\[V:|(?![^]))`, "gm"), "");
    }
    return cut;
}

// Every note of every voice: [{t: whole notes, d, midi, voice}], sorted by start.
function scoreNotes(abc) {
    const [tune] = ABCJS.parseOnly(abc);
    const marks = [...abc.matchAll(/^\[V:(\S+?)\]/gm)].map((m) => [m.index, m[1]]);
    const voiceAt = (char) => marks.findLast(([at]) => at <= char)?.[1];
    const notes = [];
    for (const track of tune.setUpAudio({ chordsOff: true }).tracks) {
        for (const e of track) {
            if (e.cmd === "note") notes.push({ t: e.start, d: e.duration, midi: e.pitch, voice: voiceAt(e.startChar) });
        }
    }
    return notes.sort((a, b) => a.t - b.t);
}

function scoreOrganNote(out, midi, when, seconds) {
    const end = when + Math.max(seconds, 0.08);
    const note = scoreAudio.createGain();
    note.gain.setValueAtTime(0, when);
    note.gain.linearRampToValueAtTime(0.14, when + 0.03);
    note.gain.setValueAtTime(0.14, end - 0.04); // a small gap between repeated notes
    note.gain.linearRampToValueAtTime(0, end);
    note.connect(out);
    for (const [harmonic, level] of SCORE_ORGAN) {
        const osc = scoreAudio.createOscillator();
        const gain = scoreAudio.createGain();
        osc.frequency.value = 440 * 2 ** ((midi - 69) / 12) * harmonic;
        gain.gain.value = level;
        osc.connect(gain).connect(note);
        osc.start(when);
        osc.stop(end + 0.05);
    }
}

function scoreChips(label, parts, on, onChange) {
    const row = document.createElement("div");
    row.className = "score-row";
    row.innerHTML = `<span class="score-label">${label}</span>`;
    for (const part of parts) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "score-chip";
        chip.textContent = part.name;
        chip.setAttribute("aria-pressed", on.has(part.name));
        chip.onclick = () => {
            if (on.has(part.name) && on.size === 1) return; // never none
            on.has(part.name) ? on.delete(part.name) : on.add(part.name);
            chip.setAttribute("aria-pressed", on.has(part.name));
            onChange();
        };
        row.append(chip);
    }
    return row;
}

// See/Hear part names and zoom, remembered on this device for every score of the book.
function savedScorePrefs() {
    try {
        return JSON.parse(prefs.get("score", "{}")) ?? {};
    } catch {
        return {};
    }
}

function initScore(root, abc) {
    const parts = scoreParts(abc);
    const saved = savedScorePrefs();
    // Saved names this song doesn't have are ignored; none left: every part.
    const named = (names) => {
        const set = new Set(parts.map((p) => p.name).filter((n) => Array.isArray(names) && names.includes(n)));
        return set.size ? set : new Set(parts.map((p) => p.name));
    };
    const show = named(saved.see);
    const hear = named(saved.hear);
    const save = () => prefs.set("score", JSON.stringify({ see: [...show], hear: [...hear], zoom: state.scale }));
    const song = root.closest(".song");
    const songShift = () => Number(song?.dataset.transpose || 0);
    const notes = scoreNotes(abc);
    const state = { scale: Math.min(2, Math.max(0.5, Number(saved.zoom) || 1)), shift: songShift(),
        qpm: Number(abc.match(/^Q:.*?(\d+)\s*$/m)?.[1]) || 90, pos: 0, playing: false, timeline: [], timer: null };
    const end = Math.max(...notes.map((n) => n.t + n.d));

    const button = (text, label, click) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "score-button";
        b.textContent = text;
        b.setAttribute("aria-label", label);
        b.onclick = click;
        return b;
    };
    const paper = document.createElement("div");
    paper.className = "score-paper";
    const play = button("▶", "Play", () => toggle());
    const tempo = document.createElement("input");
    tempo.type = "number"; tempo.min = 30; tempo.max = 240; tempo.value = state.qpm;
    tempo.className = "score-tempo";
    tempo.onchange = () => { state.qpm = Math.min(240, Math.max(30, Number(tempo.value) || 90)); restart(); };
    const zoomLabel = document.createElement("span");
    zoomLabel.className = "score-zoom";
    const bar = document.createElement("div");
    bar.className = "score-row";
    const zoomBy = (f) => { state.scale = Math.min(2, Math.max(0.5, state.scale * f)); draw(); save(); };
    bar.append(play, button("⏮", "Back to start", () => seek(0)), "♩ =", tempo,
        button("−", "Zoom out", () => zoomBy(1 / 1.25)), zoomLabel, button("+", "Zoom in", () => zoomBy(1.25)));
    const controls = document.createElement("div");
    controls.className = "score-controls";
    controls.dataset.label = "experimental";
    controls.append(bar, scoreChips("See", parts, show, () => { draw(); save(); }),
        scoreChips("Hear", parts, hear, () => { restart(); save(); }));
    root.replaceChildren(controls, paper);
    scoreRefreshers.set(root, () => {
        if (songShift() === state.shift) return;
        state.shift = songShift();
        draw();
        restart();
    });

    // ---- drawing
    function draw() {
        zoomLabel.textContent = `${Math.round(state.scale * 100)}%`;
        const shown = new Set(parts.filter((p) => show.has(p.name)).flatMap((p) => p.voices));
        // root, not paper: abcjs resizes paper to the drawing, which would feed back into the width
        const room = root.clientWidth;
        let scale = state.scale, tune;
        for (let pass = 0; pass < 3; pass++) {
            const staffwidth = Math.max(50, room / scale - 32); // abcjs adds 2 × 15 padding, then scales all
            // abcjs's own scale option does not shrink the width below 1, so it draws at 1 and the svg is scaled here
            [tune] = ABCJS.renderAbc(paper, scoreLayout(abc, shown), {
                staffwidth, add_classes: true, visualTranspose: state.shift,
                wrap: { minSpacing: 1.8, maxSpacing: 2.7, preferredMeasuresPerLine: 4 },
                clickListener: (elem) => seekToChar(elem.startChar),
            });
            const svg = paper.querySelector("svg");
            const [w, h] = [svg.getAttribute("width"), svg.getAttribute("height")].map(parseFloat);
            svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
            svg.setAttribute("width", w * scale);
            svg.setAttribute("height", h * scale);
            paper.removeAttribute("style"); // abcjs fixes its height to the unscaled drawing and clips the rest
            const wide = w * scale;
            if (wide <= room + 1) break;
            scale *= room / wide; // a bar that cannot wrap is wider than the screen: shrink it to fit
        }
        // abcjs counts qpm in beats (3/8 in 6/8, 1/2 in 2/2): 60 / beat makes 1 whole note = 1000 ms,
        // so ms = whole notes * 1000, the unit of scoreNotes and state.pos
        const timing = new ABCJS.TimingCallbacks(tune, { qpm: 60 / tune.getBeatLength() });
        state.timeline = timing.noteTimings.filter((e) => e.type === "event");
        light();
    }

    function seekToChar(char) {
        // the char arrays hold every voice's note at that time; startChar only the first voice's
        const hit = state.timeline.find((e) => e.startCharArray.some((s, i) => s <= char && char < e.endCharArray[i]))
            ?? state.timeline.find((e) => e.startChar >= char);
        if (hit) seek(hit.milliseconds / 1000);
    }

    function light() {
        paper.querySelectorAll(".score-now").forEach((n) => n.classList.remove("score-now"));
        const ms = state.pos * 1000;
        const now = state.timeline.findLast((e) => e.milliseconds <= ms);
        now?.elements.flat().forEach((n) => n.classList.add("score-now"));
    }

    // ---- playing
    const secondsPerWhole = () => 240 / state.qpm;

    function stopSound() {
        clearInterval(state.timer);
        state.out?.disconnect();
    }

    function start() {
        if (scorePlaying !== pause) scorePlaying?.();
        scorePlaying = pause;
        if (scoreAudio?.state !== "running") { // iOS leaves it suspended after backgrounding
            scoreAudio?.close();
            scoreAudio = new AudioContext();
        }
        scoreAudio.resume();
        stopSound();
        const voices = new Set(parts.filter((p) => hear.has(p.name)).flatMap((p) => p.voices));
        const queue = notes.filter((n) => voices.has(n.voice) && n.t >= state.pos - 1e-6);
        const out = state.out = scoreAudio.createGain();
        out.gain.value = 0.7;
        out.connect(scoreAudio.destination);
        const origin = scoreAudio.currentTime + 0.05, from = state.pos, spw = secondsPerWhole();
        let next = 0;
        state.playing = true;
        play.textContent = "⏸";
        state.timer = setInterval(() => {
            state.pos = from + (scoreAudio.currentTime - origin) / spw;
            while (next < queue.length && queue[next].t < state.pos + 0.4 / spw) {
                const n = queue[next++];
                scoreOrganNote(out, n.midi + state.shift, origin + (n.t - from) * spw, n.d * spw);
            }
            light();
            if (state.pos > end) { pause(); state.pos = 0; light(); }
        }, 40);
    }

    function pause() {
        stopSound();
        state.playing = false;
        play.textContent = "▶";
        if (scorePlaying === pause) scorePlaying = null;
    }

    function toggle() { state.playing ? pause() : start(); }
    function restart() { if (state.playing) start(); }
    function seek(pos) { state.pos = pos; light(); restart(); }

    draw();
    scoreRedraws.add(draw);
}

function refreshScore(song) {
    song.querySelectorAll(".score").forEach((score) => scoreRefreshers.get(score)?.());
}

// Draw a song's score once it is near the screen (as melody.js: later, not while songs
// are still getting their real height).
const scoreObserver = new IntersectionObserver((entries) => {
    entries.forEach(({ target, isIntersecting }) => {
        if (!isIntersecting) return;
        scoreObserver.unobserve(target);
        setTimeout(() => target.querySelectorAll(".score").forEach((score) => initScore(score, score.dataset.abc)), 150);
    });
}, { rootMargin: "100% 0px" });

document.querySelectorAll(".song .score").forEach((score) => scoreObserver.observe(score.closest(".song")));
