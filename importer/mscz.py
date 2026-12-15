"""MuseScore scores (.mscz) -> songs with a `score:` (ABC for abcjs, drawn by web/js/score.js).

convert(musicxml) -> ABC; lyrics(abc) -> plain text; add_scores(book, path) writes the songs.
Stdlib only. Covers: title/composer, key, meter, clefs, parts/staves/voices,
chords (harmony, in their own V:chords voice), lyrics (numbered verses), ties, slurs, fermata, tuplets,
rests, accidentals, repeats, final bar, words ("Fine", "Estrofas").
"""
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from builder.songs import SongError

from .songfile import song_name, write_song

MSCORE = "/Applications/MuseScore 4.app/Contents/MacOS/mscore"
PER_LINE = 4  # measures per system
# False = chant-style: invisible "[|]" between measures (section-end bars like "|]" are kept); True = normal bars
PLAIN_BARS = False
# abcjs reads a rest as long as or longer than the nominal bar as a whole-bar rest of exactly one bar,
# so longer rests are split into pieces of at most the nominal bar (eighths). Set from the meter in convert().
REST_CAP = 6
WARNINGS = set()  # things the converter dropped or guessed; shown after each score so a new score shows its gaps
FLAT = "FCGDAEB"  # order of sharps; flats are the reverse
STEPS = "CDEFGAB"
KINDS = {"major": "", "minor": "m", "dominant": "7", "major-seventh": "maj7",
         "minor-seventh": "m7", "diminished": "dim", "augmented": "aug",
         "suspended-fourth": "sus4", "suspended-second": "sus2",
         "dominant-ninth": "9", "half-diminished": "m7b5"}
MAJOR = ["Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"]
CHORDS = ("", 0, 0)  # the chords voice's key among the (part, staff, voice) keys


def key_alters(fifths):
    alters = {}
    if fifths > 0:
        for s in FLAT[:fifths]:
            alters[s] = 1
    else:
        for s in FLAT[::-1][:-fifths]:
            alters[s] = -1
    return alters


def split_len(n, cap=64):
    """Split a length (in eighths) into pieces ABC can write: 2^k, 3*2^k or 7*2^k, each <= cap."""
    n = Fraction(n)
    cands = sorted({Fraction(m) * Fraction(2) ** k for m in (1, 3, 7) for k in range(-4, 6)
                    if Fraction(m) * Fraction(2) ** k <= cap}, reverse=True)
    out = []
    while n > 0:
        r = next((c for c in cands if c <= n), None)
        if r is None:  # e.g. a gap of a triplet eighth: drop the rest (< 1/16 eighth)
            WARNINGS.add(f"length {float(n):.3f} eighths too short to write: dropped")
            break
        out.append(r)
        n -= r
    return out or [Fraction(0)]


def has_tuplet(ev, kind):
    return any(t.get("type") == kind for n in ev["notes"] for t in n.findall("notations/tuplet"))


def tuplet_len(evs, i):
    """Notes in the tuplet group starting at evs[i]: up to its tuplet stop (or while time-modified)."""
    n = 0
    for ev in evs[i:]:
        if ev["notes"][0].find("time-modification") is None or (n and has_tuplet(ev, "start")):
            break
        n += 1
        if has_tuplet(ev, "stop"):
            break
    return n


def beam_of(ev):
    return next((b.text for b in ev["notes"][0].findall("beam") if b.get("number") == "1"), None)


def split_times(voice_evs, mlen, meter):
    """Where a measure longer than the meter gets invisible bars (ticks from its start), so abcjs
    can wrap a long chant measure: at note starts of any voice, never inside a beam or tuplet of
    any voice. Word ends first; a piece still longer than the meter is cut between syllables too."""
    if mlen <= meter:
        return []
    cands = {ev["start"] for evs in voice_evs for ev in evs if 0 < ev["start"] < mlen}
    banned, mid_word = set(), set()
    for evs in voice_evs:
        firsts, i = set(), 0  # first note of each tuplet group
        while i < len(evs):
            tup = evs[i]["notes"][0].find("time-modification") is not None
            if tup:
                firsts.add(i)
            i += max(1, tuplet_len(evs, i)) if tup else 1
        beam_open = False
        for i, ev in enumerate(evs):
            s, e = ev["start"], ev["start"] + ev["dur"]
            tup = ev["notes"][0].find("time-modification") is not None
            beam = beam_of(ev)
            if beam_open or (tup and i not in firsts):
                banned.add(s)
            if beam_open or tup or beam:
                banned |= {t for t in cands if s < t < e}
            beam_open = beam in ("begin", "continue") or (beam_open and beam != "end")
        for t in cands:
            last = {}  # verse -> the last syllable sung before t
            for ev in evs:
                if ev["start"] < t and not ev["rest"]:
                    last.update((ly.get("number"), lyric_text(ly)) for ly in ev["notes"][0].findall("lyric"))
            if any(x.endswith("-") for x in last.values()):
                mid_word.add(t)
    ok = sorted(cands - banned)
    cuts = [t for t in ok if t not in mid_word]
    for lo, hi in zip([0] + cuts, cuts + [mlen]):
        if hi - lo > meter:
            cuts += [t for t in ok if lo < t < hi]
    return sorted(set(cuts))


def spacer(n):
    return "".join("x" + ratio(x) for x in split_len(n, REST_CAP))


def ratio(r):
    r = Fraction(r)
    if r == 1:
        return ""
    if r.denominator == 1:
        return str(r.numerator)
    if r.numerator == 1:
        return "/" + (str(r.denominator) if r.denominator != 2 else "")
    return f"{r.numerator}/{r.denominator}"


def pitch_abc(step, octave, alter, state, key):
    cur = state.get((step, octave), key.get(step, 0))
    acc = ""
    if alter != cur:
        acc = {0: "=", 1: "^", -1: "_", 2: "^^", -2: "__"}[alter]
        state[(step, octave)] = alter
    if octave >= 5:
        return acc + step.lower() + "'" * (octave - 5)
    return acc + step + "," * (4 - octave)


def clef_abc(sign, octave_change, line=None):
    if sign not in ("G", "F"):
        WARNINGS.add(f"clef {sign} drawn as alto")
    base = "treble" if sign == "G" else "bass" if sign == "F" else "alto"
    if octave_change:
        base += "-8" if octave_change < 0 else "+8"
    return base


def harmony_text(h):
    root = h.find("root/root-step").text
    a = h.find("root/root-alter")
    if a is not None:
        root += {"1": "#", "-1": "b"}.get(a.text, "")
    kind = h.find("kind")
    txt = kind.get("text")
    if txt is None:
        if kind.text not in KINDS:
            WARNINGS.add(f"chord kind '{kind.text}' not in KINDS: written as the kind name")
        txt = KINDS.get(kind.text, kind.text)
    out = root + txt
    b = h.find("bass/bass-step")
    if b is not None:
        bs = b.text
        ba = h.find("bass/bass-alter")
        if ba is not None:
            bs += {"1": "#", "-1": "b"}.get(ba.text, "")
        out += "/" + bs
    return out


def lyric_text(ly):
    # MuseScore writes an elision as "_" ("que_el"); in ABC "_" means hold, "~" joins two words on one note
    t = "".join(x.text or "" for x in ly.findall("text")).replace(" ", "~").replace("_", "~")
    syl = ly.findtext("syllabic")
    return t + ("-" if syl in ("begin", "middle") else "")


def convert(path):
    global REST_CAP
    WARNINGS.clear()
    root = ET.parse(path).getroot()
    title = root.findtext("work/work-title") or root.findtext("movement-title") or ""
    composer = ""
    for c in root.findall("identification/creator"):
        if c.get("type") == "composer":
            composer = c.text
    names = {sp.get("id"): sp.findtext("part-name") for sp in root.findall("part-list/score-part")}

    voices = {}   # (part, staff, voice) -> {"measures": {n: [events]}}
    order = []
    meta = {"fifths": 0, "beats": 4, "beat_type": 4, "div": 1}
    clefs = {}    # (part, staff) -> {measure_idx: clef}
    barlines = {}  # measure_idx -> {"left": "", "right": ""}
    extras = {}   # (part, measure_idx) -> list of (pos, kind, text)
    has_chords = False
    nmeas = 0
    mlens = {}    # measure_idx -> real length in ticks (measures here are irregular)

    for part in root.findall("part"):
        pid = part.get("id")
        div = 1
        for mi, m in enumerate(part.findall("measure")):
            nmeas = max(nmeas, mi + 1)
            pos = 0
            mp = 0  # furthest position in this measure = its real length
            for el in m:
                tag = el.tag
                if tag == "attributes":
                    d = el.findtext("divisions")
                    if d:
                        div = int(d)
                        meta["div"] = div
                    if el.find("key/fifths") is not None:
                        meta["fifths"] = int(el.findtext("key/fifths"))
                    if el.find("time/beats") is not None:
                        meta["beats"] = int(el.findtext("time/beats"))
                        meta["beat_type"] = int(el.findtext("time/beat-type"))
                    for c in el.findall("clef"):
                        st = int(c.get("number", "1"))
                        clefs.setdefault((pid, st), {})[mi] = clef_abc(
                            c.findtext("sign"), int(c.findtext("clef-octave-change") or 0))
                elif tag == "backup":
                    pos -= int(el.findtext("duration"))
                elif tag == "forward":
                    pos += int(el.findtext("duration"))
                    mp = max(mp, pos)
                elif tag == "harmony":
                    extras.setdefault((pid, mi), []).append((pos, '"' + harmony_text(el) + '"'))
                    has_chords = True
                elif tag == "direction":
                    for w in el.findall("direction-type/words"):
                        if w.text:
                            extras.setdefault((pid, mi), []).append((pos, '"^' + w.text.strip() + '"'))
                elif tag == "barline":
                    loc = el.get("location", "right")
                    b = barlines.setdefault(mi, {})
                    rep = el.find("repeat")
                    style = el.findtext("bar-style")
                    if rep is not None:
                        b[loc] = "|:" if rep.get("direction") == "forward" else ":|"
                    elif style == "light-heavy":
                        b[loc] = "|]"
                    elif style not in (None, "none", "regular"):
                        WARNINGS.add(f"barline style '{style}' ignored")
                    if el.find("ending") is not None:
                        WARNINGS.add("volta endings ignored")
                elif tag == "note":
                    dur = int(el.findtext("duration") or 0)
                    is_chord = el.find("chord") is not None
                    if el.find("grace") is not None:
                        WARNINGS.add("grace notes dropped")
                        continue
                    if el.find("pitch") is None and el.find("rest") is None:
                        WARNINGS.add("unpitched notes (percussion) not handled")
                    staff = int(el.findtext("staff") or 1)
                    voice = int(el.findtext("voice") or 1)
                    key = (pid, staff, voice)
                    if key not in voices:
                        voices[key] = {}
                        order.append(key)
                    evs = voices[key].setdefault(mi, [])
                    if is_chord and evs:
                        evs[-1]["notes"].append(el)
                        continue
                    ev = {"start": pos, "dur": dur, "notes": [el], "rest": el.find("rest") is not None,
                          "full": el.find("rest") is not None and el.find("rest").get("measure") == "yes"}
                    evs.append(ev)
                    pos += dur
                    mp = max(mp, pos)
            mlens[mi] = max(mlens.get(mi, 0), mp)

    REST_CAP = Fraction(meta["beats"] * 8, meta["beat_type"])
    if root.find(".//transpose") is not None:
        WARNINGS.add("transposing instrument: written pitch used, transpose ignored")
    div = meta["div"]
    unit = Fraction(div, 2)  # L:1/8
    key = key_alters(meta["fifths"])

    def voice_id(k):
        return "chords" if k == CHORDS else f"v{order.index(k) + 1}"

    meter = Fraction(meta["beats"] * 4 * div, meta["beat_type"])
    splits = {mi: split_times([voices[k].get(mi, []) for k in order], mlens[mi], meter) for mi in range(nmeas)}

    # build per voice, per measure: (music string, {verse: [syllables]})
    built = {}
    chords = {}  # measure -> the chords voice: x rests as long as the top voice's notes, carrying its chord symbols
    for k in order:
        pid, staff, vn = k
        slur_open = 0
        # chords and words only above the top piano voice
        main = k == order[0]
        mus = {}
        for mi in range(nmeas):
            mlen = Fraction(mlens[mi])
            evs = voices[k].get(mi, [])
            ex = sorted(extras.get((pid, mi), []), key=lambda x: x[0]) if main else []
            state = {}  # abcjs resets accidentals at every bar, invisible ones too
            cuts = splits[mi]

            def segs(a, b):
                """Lengths of [a, b) cut at this measure's invisible bars."""
                pts = [a] + [t for t in cuts if a < t < b] + [b]
                return [Fraction(y - x) for x, y in zip(pts, pts[1:])]

            def fill(a, b):
                lens = segs(a, b)
                if len(lens) > 1:
                    state.clear()
                return " [|] ".join(spacer(n / unit) for n in lens)

            def bar_at(t):  # an invisible bar where a note or gap starts
                if t in cuts:
                    parts.append("[|]")
                    cparts.append("[|]")
                    state.clear()
            parts = []
            cparts = []
            lyr = {}
            cur = Fraction(0)
            nnotes = 0  # written notes (tied pieces too): each takes one w: syllable
            left = 0  # notes still to come in the current tuplet group
            # whole measure silence for absent voices
            if not evs:
                parts.append(fill(0, mlen))
                mus[mi] = (" ".join(parts), lyr, 0)
                if main:
                    chords[mi] = (" ".join(parts), {}, 0)
                continue
            for ei, ev in enumerate(evs):
                if Fraction(ev["start"]) > cur:
                    bar_at(cur)
                    gap = fill(cur, ev["start"])
                    parts.append(gap)
                    cparts.append(gap)
                    cur = Fraction(ev["start"])
                bar_at(ev["start"])
                pre = cpre = ""
                # items positioned after the last note (e.g. "Fine") go on the last note
                while ex and (ex[0][0] <= ev["start"] or ev is evs[-1]):
                    item = ex.pop(0)[1]
                    if item.startswith('"^'):
                        pre += item
                    else:
                        cpre += item
                n0 = ev["notes"][0]
                tm = n0.find("time-modification")
                dur = Fraction(ev["dur"])
                lens = segs(ev["start"], ev["start"] + ev["dur"])  # written lengths, cut at the bars
                if tm is not None:
                    act = int(tm.findtext("actual-notes"))
                    nor = int(tm.findtext("normal-notes"))
                    dur = dur * act / nor
                    lens = [dur]  # never cut: no bar falls inside a tuplet
                    if not left or has_tuplet(ev, "start"):
                        left = tuplet_len(evs, ei)
                        pre += f"({act}:{nor}:{left}"
                        gsound, gcpre = Fraction(0), ""
                    left -= 1
                    # abcjs crashes on tuplets of x spacers: the chords voice gets one spacer per group,
                    # its sounding length. shortcut: chords inside a group go at its start
                    gsound += Fraction(ev["dur"])
                    gcpre += cpre
                    if not left:
                        cparts.append(gcpre + spacer(gsound / unit))
                else:
                    left = 0
                    cparts.append(cpre + " [|] ".join(spacer(n / unit) for n in lens))
                for sl in n0.findall("notations/slur"):
                    if sl.get("type") == "start":
                        pre += "("
                if n0.find("notations/fermata") is not None:
                    pre += "!fermata!"
                if n0.find("notations/articulations/breath-mark") is not None:
                    pre += "!breath!"
                # a note across an invisible bar: tied pieces, one per segment
                bodies, before = [], nnotes
                for si, seg in enumerate(lens):
                    if si:
                        state.clear()
                    pieces = split_len(seg / unit, REST_CAP if ev["rest"] else 64)
                    if ev["rest"]:
                        bodies.append("".join("z" + ratio(x) for x in pieces))
                        continue
                    nnotes += len(pieces)
                    ps, ties = [], []
                    for n in ev["notes"]:
                        p = n.find("pitch")
                        a = p.findtext("alter")
                        ps.append(pitch_abc(p.findtext("step"), int(p.findtext("octave")),
                                            int(float(a)) if a else 0, state, key))
                        ties.append(any(t.get("type") == "start" for t in n.findall("tie")))
                    bits = []
                    for i, x in enumerate(pieces):
                        more = i < len(pieces) - 1 or si < len(lens) - 1
                        ts = ["-" if (tie or more) else "" for tie in ties]
                        bits.append(ps[0] + ratio(x) + ts[0] if len(ps) == 1
                                    else "[" + "".join(q + t for q, t in zip(ps, ts)) + "]" + ratio(x))
                    bodies.append("".join(bits))
                body = " [|] ".join(bodies)
                post = ""
                for sl in n0.findall("notations/slur"):
                    if sl.get("type") == "stop":
                        post += ")"
                beamed = any(b.get("number") == "1" and b.text in ("begin", "continue")
                             for b in n0.findall("beam"))
                # \x01 = no space after this note, so ABC beams it with the next
                parts.append(pre + body + post + ("\x01" if beamed else ""))
                cur += Fraction(ev["dur"])
                if not ev["rest"]:
                    seen = {}
                    for ly in n0.findall("lyric"):
                        seen[int(ly.get("number", "1"))] = lyric_text(ly)
                    for num in set(list(lyr.keys()) + list(seen.keys())):
                        lyr.setdefault(num, [])
                    for num in lyr:
                        lyr[num].append(seen.get(num, "*"))
                    # pad verses that started later with '*' for earlier notes
                    count = max([len(v) for v in lyr.values()] or [0])
                    for num in lyr:
                        while len(lyr[num]) < count:
                            lyr[num].insert(0, "*")
                        lyr[num] += ["*"] * (nnotes - before - 1)  # the note's extra tied pieces
            if cur < mlen:
                bar_at(cur)
                parts.append(fill(cur, mlen))
                cparts.append(parts[-1])
            mus[mi] = (" ".join(parts).replace("\x01 ", "").replace("\x01", ""), lyr, nnotes)
            if main:
                chords[mi] = (" ".join(cparts), {}, 0)
        built[k] = mus
    voices_out = order + ([CHORDS] if has_chords else [])
    built[CHORDS] = chords

    # header
    out = ["X:1", f"T:{title}"]
    if composer:
        out.append(f"C:{composer}")
    out += [f"M:{meta['beats']}/{meta['beat_type']}", "L:1/8"]
    fifths = meta["fifths"]
    out.append(f"K:{MAJOR[fifths + 7]}")
    # score: piano = brace of its staves; each other part its own staff
    groups, bgroup = [], []
    bracket, inside = set(), False
    for el in root.find("part-list"):
        if el.tag == "part-group":
            inside = el.get("type") == "start" and el.findtext("group-symbol") == "bracket"
        elif el.tag == "score-part" and inside:
            bracket.add(el.get("id"))
    for pid in names:
        staves = {}
        for k in order:
            if k[0] == pid:
                staves.setdefault(k[1], []).append(voice_id(k))
        if has_chords and order[0][0] == pid:  # last on the top staff, so the other voices keep their stems
            staves[order[0][1]].append("chords")
        sts = ["(" + " ".join(v) + ")" if len(v) > 1 else v[0] for _, v in sorted(staves.items())]
        item = "{" + " | ".join(sts) + "}" if len(sts) > 1 else (sts[0] if sts else None)
        if item:
            (bgroup if pid in bracket else groups).append(item)
    if bgroup:  # shortcut: bracketed parts are placed last, true here; upgrade if a bracket comes before other parts
        groups.append("[" + " | ".join(bgroup) + "]")
    out.append("%%score " + " | ".join(groups))
    for k in order:
        pid, staff, vn = k
        c = clefs.get((pid, staff), {}).get(0, "treble")
        nm = names[pid] if k == min(q for q in order if q[0] == pid) else ""
        out.append(f'V:{voice_id(k)} clef={c} name="{nm}"')
    if has_chords:
        out.append("V:chords")

    last_clef = {}
    for start in range(0, nmeas, PER_LINE):
        for k in voices_out:
            out.append(f"[V:{voice_id(k)}]")
            line = []
            lyrics = {}
            for mi in range(start, min(start + PER_LINE, nmeas)):
                txt, lyr, _ = built[k][mi]
                cl = clefs.get((k[0], k[1]), {}).get(mi)
                if cl and cl != last_clef.get(k, clefs.get((k[0], k[1]), {}).get(0)):
                    txt = f"[K:clef={cl}] " + txt
                if cl:
                    last_clef[k] = cl
                b = barlines.get(mi, {})
                # an invisible bar is still a place abcjs may wrap the line
                plain = "|" if PLAIN_BARS else "" if barlines.get(mi + 1, {}).get("left") else "[|]"
                bar = b.get("right", plain)
                left = b.get("left", "")
                if left:
                    txt = left + " " + txt
                line.append(txt + " " + bar)
                for num, syl in lyr.items():
                    lyrics.setdefault(num, {})[mi] = syl
            out.append(" ".join(line))
            for num in sorted(lyrics):
                if not any(s != "*" for sl in lyrics[num].values() for s in sl):
                    continue
                bars = []
                for mi in range(start, min(start + PER_LINE, nmeas)):
                    n_notes = built[k][mi][2]
                    sl = list(lyrics[num].get(mi, []))
                    sl += ["*"] * (n_notes - len(sl))
                    bars.append(" ".join(sl))
                out.append("w: " + (" | " if PLAIN_BARS else " ").join(bars))
    return "\n".join(out) + "\n"


def lyrics(abc):
    """Plain text of the lyrics: per system, the w: lines of the first voice that has any.
    Systems with several w: lines (numbered verses) are regrouped verse by verse."""
    systems, first, voice = [], None, None
    for line in abc.splitlines():
        m = re.match(r"\[V:(\w+)\]", line)
        if m:
            voice = m.group(1)
            first = first or voice
            if voice == first:
                systems.append({"w": {}, "m": {}})
        elif line.startswith("w:") and systems:
            systems[-1]["w"].setdefault(voice, []).append(line[2:])
        elif systems and voice:
            systems[-1]["m"][voice] = line
    chosen = []
    for s in systems:
        for voice, ws in s["w"].items():  # the first voice that has words
            chords = s["m"].get("chords")
            # chords above the first line only: in numbered verses they would repeat for every verse
            chosen.append([w_chords(ws[0], s["m"][voice], chords) if chords else w_text(ws[0])]
                          + [w_text(w) for w in ws[1:]])
            break
    blocks = []  # runs of systems with the same number of w: lines
    for lines in chosen:
        if blocks and len(blocks[-1][0]) == len(lines):
            blocks[-1].append(lines)
        else:
            blocks.append([lines])
    out = []
    for block in blocks:
        verses = ["\n".join(sys_lines[i] for sys_lines in block) for i in range(len(block[0]))]
        out.append("\n\n".join(verses))
    return "\n\n".join(out) + "\n"


ABC_TOKEN = re.compile(
    r'"(?P<ann>[^"]*)"|!\w+!|\[\|\]|\[[A-Za-z]:[^\]]*\]|\((?P<p>\d+)(?::(?P<q>\d+))?(?::(?P<r>\d+))?'
    r"|\[[^\]]+\](?P<bd>\d*(?:/\d*)?)|(?P<n>[\^_=]*[A-Ga-gzx][,']*)(?P<nd>\d*(?:/\d*)?)|\S")


def abc_events(line):
    """Notes of one ABC music line: [{t (eighths), rest, chords}]; tuplets scaled, bars and decorations skipped."""
    out, t, scale, left, pending = [], Fraction(0), Fraction(1), 0, []

    def length(s):
        a, _, b = s.partition("/")
        return Fraction(int(a or 1), int(b or 2) if "/" in s else 1)

    for m in ABC_TOKEN.finditer(line):
        if m["ann"] is not None:
            if not m["ann"].startswith("^"):
                pending.append(m["ann"])
        elif m["p"]:
            scale, left = Fraction(int(m["q"] or 2), int(m["p"])), int(m["r"] or m["p"])
        elif m["bd"] is not None or m["n"]:
            out.append({"t": t, "rest": bool(m["n"]) and m["n"] in ("z", "x"), "chords": pending})
            t += length(m["bd"] if m["bd"] is not None else m["nd"]) * scale
            pending = []
            left -= 1
            if left <= 0:
                scale, left = Fraction(1), 0
    return out


def w_chords(w, music, chords):
    """One w: line as text with a chord line above it: each chord of the chords voice goes over the
    syllable of the first note that starts at or after it (a chord under a held note moves to the next
    syllable). Words follow the notes one by one."""
    notes = [e for e in abc_events(music) if not e["rest"]]
    spots = [(e["t"], c) for e in abc_events(chords) for c in e["chords"]]
    text, cols = "", []
    for i, tok in enumerate(t for t in w.split() if t != "|"):
        cols.append(len(text))
        if tok in ("*", "_"):
            continue
        tok = tok.replace("~", " ").replace("_", "")
        text += tok[:-1] if tok.endswith("-") else tok + " "
    line = ""
    for t, name in spots:
        i = next((i for i, n in enumerate(notes) if n["t"] >= t), len(notes) - 1)
        col = cols[i] if 0 <= i < len(cols) else len(text)
        line = line.ljust(max(col, len(line) + 1 if line else 0)) + name
    return f"{line}\n{text.strip()}" if line else text.strip()


def w_text(w):
    """One w: line as text: syllables joined at "-", "~" a space, "*" "_" "|" dropped."""
    text = ""
    for tok in w.split():
        if tok in ("*", "_", "|"):
            continue
        tok = tok.replace("~", " ").replace("_", "")
        text += tok[:-1] if tok.endswith("-") else tok + " "
    return text.strip()


def mscz_to_abc(mscz):
    """Export the .mscz to MusicXML with MuseScore (into a temp folder) and convert it."""
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "out.musicxml"
        subprocess.run([MSCORE, "-o", str(xml), str(mscz)], check=True, capture_output=True)
        return convert(xml)


def header(abc, field):
    m = re.search(rf"^{field}:(.*)$", abc, re.M)
    return m.group(1).strip() if m else ""


def add_scores(book, path, log=print):
    """Each .mscz (path, or every .mscz in the folder path) -> a song with its score and lyrics;
    the .mscz is copied to <book>/sources/. Returns the paths written."""
    path = Path(path).expanduser()
    files = sorted(path.glob("*.mscz")) if path.is_dir() else [path]
    written = []
    for mscz in files:
        try:
            abc = mscz_to_abc(mscz)
        except Exception as e:  # one bad score must not stop the folder
            log(f"{mscz.name}: couldn't read it ({type(e).__name__}: {e})")
            continue
        title, autor = header(abc, "T") or mscz.stem, header(abc, "C") or None
        name = song_name(book, title, autor)
        if (book.songs_dir / f"{name}.md").exists():
            log(f"{mscz.name}: skipped, songs/{name}.md already exists")
            continue
        try:
            song = write_song(book, title, autor, None, None, {}, lyrics(abc), key=header(abc, "K"), score=abc)
        except SongError as e:
            log(f"{mscz.name}: not added ({e})")
            continue
        (book.root / "sources").mkdir(exist_ok=True)
        shutil.copy2(mscz, book.root / "sources" / mscz.name)
        written.append(song)
        log(f"{mscz.name}: added songs/{song.name}")
        for w in sorted(WARNINGS):
            log(f"  warning: {w}")
    return written
