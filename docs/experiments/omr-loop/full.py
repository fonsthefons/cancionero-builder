"""Full score of a page: the decided notes (decide.py) with lyrics and chords, as MusicXML and multi-voice ABC.

    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/full.py [PAGE...]   # default: every page with a .ref.abc
    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/full.py selftest

Run first (pdf-worker's venv): ocr.py (Apple Vision lines, scratch/omr/ocr/) and textlayer.py (scratch/omr/textlayer/).
Text, per page:
- a usable PDF text layer (textlayer.py) replaces everything: its onsets are the page's distinct note starts in
  order, each chord/syllable goes to the top voice's note there;
- else Audiveris: each decided voice is aligned to its Audiveris voice (vote.align) and the aligned notes take its
  lyrics (all verses, renumbered 1.. per system) and harmonies; then a system with no lyrics takes the OCR lines
  under its staff, one with no chords the OCR lines above it whose words all parse as chords (score.CHORD),
  each word placed at the note nearest in x. Note x is estimated from the bar's box and the note's offset.
Chords always sit on the top voice's note at or before their time. Writes scratch/omr/out/<page>.musicxml and
.abc (score.load must read the same notes back) and prints lyrics/chords before (Audiveris) -> after vs the reference.
"""
import json
import re
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).parent))
from audiveris import merged  # noqa: E402
from bars import AUDIVERIS, pair_idx, read  # noqa: E402
from decide import FLATS, SHARPS, note_type  # noqa: E402
from score import CHORD, FIFTHS, FLAT_ORDER, SHARP_ORDER, load, norm_chord, score  # noqa: E402
from vote import PAGES, WORK, align, tokens  # noqa: E402

DECIDE = WORK.parent / "decide"
OCR = WORK.parent / "ocr"
TEXT = WORK.parent / "textlayer"
OUT = WORK.parent / "out"
DIV = 48
KIND = {"": "major", "m": "minor", "7": "dominant", "m7": "minor-seventh"}  # norm_chord's suffixes
SUFFIX = re.compile(r"(?:m|7|m7|maj7|6|9|4-6)$")  # an OCR word that only finishes the chord before it ("Re m")
CLEF_ABC = {"G": "treble", "F": "bass", "C": "alto"}


def page_notes(data: dict) -> dict:
    """voice -> [{"p", "d", "bar", "off", "ly": {verse: [syllabic, text]}, "h": [chords]}] from the decided bars.
    shortcut: notes are sequential (the bar JSON keeps no chord stacks; the 6 pivots have none)."""
    out = {}
    for bar in data["bars"]:
        for v in bar["voices"]:
            off = 0.0
            for p, d in v.get("decided", v["notes"]):
                out.setdefault(v["voice"], []).append({"p": p, "d": d, "bar": bar["bar"], "off": round(off, 4), "ly": {}, "h": []})
                off += d
    return out


def from_audiveris(voices: dict, aud: dict) -> None:
    mine = {"voices": [{"p": [n["p"] for n in voices[k]], "d": [n["d"] for n in voices[k]]} for k in sorted(voices)]}
    for vi, j in zip(sorted(voices), pair_idx(mine, aud)):
        if j is None:
            continue
        av, pend = aud["voices"][j], []
        for a, b in align(tokens(av), [(n["p"], n["d"]) for n in voices[vi]]):
            if a is not None and b is None:
                pend += av["h"][a]  # a dropped Audiveris note's chord moves to the next kept note
            elif a is not None:  # a rest sings nothing (ABC could not even hold it)
                n = voices[vi][b]
                n["ly"], n["h"], pend = dict(av["ly"][a]) if n["p"] else {}, pend + av["h"][a], []


def to_top(voices: dict) -> None:
    """Every chord onto the top voice's note at or before its time (document order for score.py), and a lower
    voice's syllable onto the top voice's note at the same time when that one has none for the verse."""
    top = sorted(voices)[0]
    for vi in sorted(voices)[1:]:
        for n in voices[vi]:
            at = [t for t in voices[top] if t["bar"] == n["bar"] and t["off"] <= n["off"] + 1e-6]
            if not at:
                continue
            at[-1]["h"], n["h"] = at[-1]["h"] + n["h"], []
            if at[-1]["off"] == n["off"] and at[-1]["p"]:
                for k in [k for k in n["ly"] if k not in at[-1]["ly"]]:
                    at[-1]["ly"][k] = n["ly"].pop(k)


def renumber(voices: dict, system: dict) -> None:
    """Lyric verse numbers 1.. per system (Audiveris numbers a system's first line 2 when it misses one)."""
    for s in set(system.values()):
        ns = [n for v in voices.values() for n in v if system[n["bar"]] == s]
        new = {k: str(i + 1) for i, k in enumerate(sorted({k for n in ns for k in n["ly"]}, key=lambda k: int(k) if k.isdigit() else 99))}
        for n in ns:
            n["ly"] = {new[k]: x for k, x in n["ly"].items()}


def syllabic(prev_hyphen: bool, hyphen: bool) -> str:
    return {(False, False): "single", (False, True): "begin", (True, True): "middle", (True, False): "end"}[prev_hyphen, hyphen]


def from_textlayer(voices: dict, tl: dict) -> None:
    for v in voices.values():
        for n in v:
            n["ly"], n["h"] = {}, []
    top = sorted(voices)[0]
    onsets = sorted({(n["bar"], n["off"]) for v in voices.values() for n in v if n["p"]})
    if len(onsets) != tl["onsets"]:
        print(f"  text layer: {tl['onsets']} onsets, decided notes {len(onsets)}: mapped by index", flush=True)

    def note(k):
        if k >= len(onsets):
            return None
        at = [n for vi in sorted(voices, key=lambda v: v != top) for n in voices[vi] if (n["bar"], n["off"]) == onsets[k]]
        return at[0] if at else None

    for c in tl["chords"]:
        if (n := note(c["onset"])) is not None:
            n["h"].append(norm_chord(c["text"]))
    prev = {}
    for syl in tl["lyrics"]:
        v = str(syl["verse"])
        if (n := note(syl["onset"])) is not None:
            n["ly"][v] = [syllabic(prev.get(v, False), syl["hyphen"]), syl["text"]]
        prev[v] = syl["hyphen"]


def layout(data: dict, fifths: int) -> tuple[dict, dict]:
    """(system -> (staff top, staff bottom, interline, x0, x1), bar -> (x0, x1) where its notes sit), page pixels.
    A bar whose box is off its system's staves (bars.py can give a system's first bar the previous system's last
    Audiveris bar) gets the gap between its neighbours; a system's first bar loses its clef/key(/time) header."""
    bars = data["bars"]
    ys = {}  # system -> Counter of (first staff top, first staff bottom, last staff bottom)
    for b in bars:
        if b["boxes"]:
            ys.setdefault(b["system"], Counter())[b["boxes"][0][1], b["boxes"][0][3], b["boxes"][-1][3]] += 1
    good = {b["bar"]: b["boxes"][0] for b in bars
            if b["boxes"] and (b["boxes"][0][1], b["boxes"][0][3], b["boxes"][-1][3]) == ys[b["system"]].most_common(1)[0][0]}
    starts = [b["bar"] for b in bars if b["bar"] == 0 or bars[b["bar"] - 1]["system"] != b["system"]]
    left = min((good[b][0] for b in starts if b in good), default=None)
    right = max((g[2] for g in good.values()), default=None)
    geo, xs = {}, {}
    for s, c in ys.items():
        y0, y1, ylast = c.most_common(1)[0][0]
        sp = (y1 - y0) / 8  # omr_boxes pads the 4-space staff by 2 spaces each side
        geo[s] = [y0 + 2 * sp, ylast - 2 * sp, sp, 1e9, 0]
    for b in bars:
        k, s = b["bar"], b["system"]
        if s not in geo:
            continue
        same = lambda j: 0 <= j < len(bars) and bars[j]["system"] == s and j in good  # noqa: E731
        x0 = good[k][0] if k in good else good[k - 1][2] if same(k - 1) else left if k in starts else None
        x1 = good[k][2] if k in good else good[k + 1][0] if same(k + 1) else right
        if x0 is None or x1 is None:
            continue
        geo[s][3], geo[s][4] = min(geo[s][3], x0), max(geo[s][4], x1)
        if k in starts:  # shortcut: header width guessed in staff spaces (clef 6, a space per key accidental, time 2)
            x0 += (6 + abs(fifths) + 2 * (k == 0)) * geo[s][2]
        xs[k] = (x0, x1)
    return {s: tuple(g) for s, g in geo.items()}, xs


def note_x(data: dict, xs: dict, n: dict) -> float | None:
    """shortcut: notes spread evenly by offset over the bar (no notehead positions on scans); use Audiveris's
    note positions from the .omr if placements prove too rough."""
    if n["bar"] not in xs:
        return None
    x0, x1 = xs[n["bar"]]
    length = max(sum(d for _, d in v.get("decided", v["notes"])) for v in data["bars"][n["bar"]]["voices"]) or 1
    return x0 + (x1 - x0) * (0.08 + 0.84 * n["off"] / length)


def ocr_lines(lines: list, geo: dict) -> dict:
    """(system, "above"|"below") -> OCR lines within 8 staff spaces of that side of the staff."""
    out = {}
    for ln in lines:
        x0, y0, x1, y1 = ln["box"]
        cy, best = (y0 + y1) / 2, None
        for s, (top, bot, sp, sx0, sx1) in geo.items():
            if x1 < sx0 - 4 * sp or x0 > sx1:
                continue
            side, dist = ("above", top - cy) if cy < top else ("below", cy - bot) if cy > bot else (None, 0)
            if side and dist < 8 * sp and (best is None or dist < best[0]):
                best = (dist, s, side)
        if best:
            out.setdefault(best[1:], []).append(ln)
    return out


def words(ln: dict):
    """(text, x left, x centre, hyphen follows) per word of an OCR line, x by character position."""
    t, (x0, _, x1, _) = ln["text"].replace("—", "-").replace("–", "-"), ln["box"]
    at = lambda i: x0 + (x1 - x0) * i / max(1, len(t))  # noqa: E731
    for m in re.finditer(r"[^\s\-_]+", t):
        yield m.group(), at(m.start()), at((m.start() + m.end()) / 2), t[m.end():].lstrip().startswith("-")


def ocr_chords(ln: dict) -> list | None:
    """[(chord, x)] when every word of the line is a chord ("Re m" joined), else None."""
    out = []
    for w, x, _, _ in words(ln):
        if out and SUFFIX.match(w) and not out[-1][0].endswith(tuple("m7")):
            out[-1] = (out[-1][0] + w, out[-1][1])
        else:
            out.append((w, x))
    return out if out and all(CHORD.match(c) for c, _ in out) else None


def from_ocr(voices: dict, data: dict, lines: list, system: dict, fifths: int) -> dict:
    """Fill systems with no lyrics / no chords from OCR; returns counts added."""
    (geo, xs), top = layout(data, fifths), sorted(voices)[0]
    bands, added = ocr_lines(lines, geo), {"chords": 0, "syllables": 0}
    for s in geo:
        ns = [(n, note_x(data, xs, n)) for n in voices[top] if system[n["bar"]] == s]
        ns = [(n, x) for n, x in ns if x is not None]
        if not ns:
            continue
        if not any(n["h"] for v in voices.values() for n in v if system[n["bar"]] == s):
            for ln in bands.get((s, "above"), []):
                for c, x in ocr_chords(ln) or []:
                    min(ns, key=lambda t: abs(t[1] - x))[0]["h"].append(norm_chord(c))
                    added["chords"] += 1
        if not any(n["ly"] for v in voices.values() for n in v if system[n["bar"]] == s):
            rows = []  # lines on one baseline make one verse
            for ln in sorted(bands.get((s, "below"), []), key=lambda ln: ln["box"][1]):
                if ocr_chords(ln):
                    continue
                cy = (ln["box"][1] + ln["box"][3]) / 2
                if rows and abs(cy - rows[-1][0]) < (ln["box"][3] - ln["box"][1]) / 2:
                    rows[-1][1].append(ln)
                else:
                    rows.append((cy, [ln]))
            sung = [(n, x) for n, x in ns if n["p"]]
            for verse, (_, row) in enumerate(rows, 1):
                syls = sorted((w for ln in row for w in words(ln)), key=lambda w: w[2])
                j, prev = 0, False
                for text, _, x, hyphen in syls:
                    if j >= len(sung):
                        break
                    k = min(range(j, len(sung)), key=lambda i: abs(sung[i][1] - x))  # nearest, never going back
                    sung[k][0]["ly"][str(verse)] = [syllabic(prev, hyphen), text]
                    j, prev = k + 1, hyphen
                    added["syllables"] += 1
    return added


def spell(p: int, fifths: int) -> tuple[str, int, int]:
    n = (FLATS if fifths < 0 else SHARPS)[p % 12]
    return n[0], {"#": 1, "b": -1}.get(n[1:], 0), p // 12 - 1


def key_alter(fifths: int) -> dict:
    return {s: 1 for s in SHARP_ORDER[:fifths]} if fifths > 0 else {s: -1 for s in FLAT_ORDER[:-fifths]}


def harmony_xml(c: str) -> str:
    m = re.match(r"([A-G])([#b]?)(.*)$", c)
    alter = f"<root-alter>{1 if m.group(2) == '#' else -1}</root-alter>" if m.group(2) else ""
    return (f"<harmony><root><root-step>{m.group(1)}</root-step>{alter}</root>"
            f"<kind text='{m.group(3)}'>{KIND.get(m.group(3), 'major')}</kind></harmony>")


def write_xml(voices: dict, keys: list, clefs: dict, fifths: int, time, system: dict, n: int) -> str:
    kalt = key_alter(fifths)
    out = ["<?xml version='1.0' encoding='UTF-8'?><score-partwise version='3.1'><part-list>"]
    parts = sorted({keys[vi][0] for vi in voices})
    out += [f"<score-part id='P{pi + 1}'><part-name/></score-part>" for pi in parts] + ["</part-list>"]
    for pi in parts:
        vis = [vi for vi in sorted(voices) if keys[vi][0] == pi]
        staves = sorted({keys[vi][1] for vi in vis})
        out.append(f"<part id='P{pi + 1}'>")
        for b in range(n):
            out.append(f"<measure number='{b + 1}'>")
            if b and system[b] != system[b - 1]:
                out.append("<print new-system='yes'/>")
            if b == 0:
                t = f"<time><beats>{time[0]}</beats><beat-type>{time[1]}</beat-type></time>" if time else ""
                cl = "".join(f"<clef number='{s}'><sign>{clefs.get((pi, s), ['G', 2])[0]}</sign><line>{clefs.get((pi, s), ['G', 2])[1]}</line></clef>"
                             for s in staves)
                out.append(f"<attributes><divisions>{DIV}</divisions><key><fifths>{fifths}</fifths></key>{t}"
                           f"{f'<staves>{len(staves)}</staves>' if len(staves) > 1 else ''}{cl}</attributes>")
            back = 0
            for vi in vis:
                notes = [x for x in voices[vi] if x["bar"] == b and x["d"] > 0]
                if not notes:
                    continue
                if back:
                    out.append(f"<backup><duration>{back}</duration></backup>")
                state = {}
                for x in notes:
                    out += [harmony_xml(c) for c in x["h"] if c]
                    name, dot = note_type(x["d"])
                    if x["p"]:
                        step, alter, octave = spell(x["p"], fifths)
                        acc = "" if state.get((step, octave), kalt.get(step, 0)) == alter else \
                            f"<accidental>{ {1: 'sharp', -1: 'flat', 0: 'natural'}[alter]}</accidental>"
                        state[step, octave] = alter
                        pitch = f"<pitch><step>{step}</step>{f'<alter>{alter}</alter>' if alter else ''}<octave>{octave}</octave></pitch>"
                    else:
                        pitch, acc = "<rest/>", ""
                    ly = "".join(f"<lyric number='{k}'><syllabic>{s}</syllabic><text>{escape(t)}</text></lyric>"
                                 for k, (s, t) in sorted(x["ly"].items()))
                    out.append(f"<note>{pitch}<duration>{round(x['d'] * DIV)}</duration><voice>{keys[vi][2]}</voice><type>{name}</type>"
                               f"{'<dot/>' if dot else ''}{acc}<staff>{keys[vi][1]}</staff>{ly}</note>")
                back = sum(round(x["d"] * DIV) for x in notes)
            out.append("</measure>")
        out.append("</part>")
    return "".join(out) + "</score-partwise>\n"


def abc_note(x: dict, fifths: int, state: dict) -> str:
    """shortcut: tuplets written as plain fractions (score.py reads them; abcjs draws them unbracketed)."""
    f = Fraction(x["d"]).limit_denominator(64)
    dur = (str(f.numerator) if f.numerator != 1 else "") + (f"/{f.denominator}" if f.denominator != 1 else "")
    chords = "".join(f'"{c}"' for c in x["h"] if c)
    if not x["p"]:
        return f"{chords}z{dur}"
    step, alter, octave = spell(x["p"], fifths)
    letter = step.lower() + "'" * (octave - 5) if octave >= 5 else step + "," * (4 - octave)
    acc = ""
    if state.get(letter, key_alter(fifths).get(step, 0)) != alter:
        acc = {1: "^", -1: "_", 0: "="}[alter]
        state[letter] = alter
    return f"{chords}{acc}{letter}{dur}"


def write_abc(stem: str, voices: dict, keys: list, clefs: dict, fifths: int, time, system: dict, n: int) -> str:
    key = {v: k for k, v in FIFTHS.items()}.get(fifths, "C")
    out = ["X:1", f"T:{stem}", f"M:{time[0]}/{time[1]}" if time else "M:none", "L:1/4", f"K:{key}"]
    out += [f"V:{vi + 1} clef={CLEF_ABC.get(clefs.get(keys[vi][:2], ['G'])[0], 'treble')}" for vi in sorted(voices)]
    systems = sorted(set(system.values()))
    for s in systems:
        bars = [b for b in range(n) if system[b] == s]
        for vi in sorted(voices):
            out.append(f"V:{vi + 1}")
            music = []
            for b in bars:
                state = {}
                music.append(" ".join(abc_note(x, fifths, state) for x in voices[vi] if x["bar"] == b and x["d"] > 0) or "x")
            out.append(" | ".join(music) + (" |]" if s == systems[-1] else " |"))
            sung = [x for x in voices[vi] if system[x["bar"]] == s and x["p"] and x["d"] > 0]
            for verse in sorted({k for x in sung for k in x["ly"]}, key=lambda k: int(k) if k.isdigit() else 99):
                w = ""
                for x in sung:
                    syl, text = x["ly"].get(verse, ["single", ""])
                    text = re.sub(r"[\s\-_*|~\\%]", "", text) or "*"
                    w += text + ("-" if syl in ("begin", "middle") and text != "*" else " ")
                out.append("w: " + w.strip())
    return "\n".join(out) + "\n"


def build(stem: str) -> dict:
    data = json.loads((DECIDE / f"{stem}.json").read_text())
    piv_path = merged(stem) if data["pivot"] == AUDIVERIS else WORK / f"{stem}_{data['pivot']}.musicxml"
    pivot = read(piv_path, data["pivot"])
    voices = page_notes(data)
    system = {bar["bar"]: bar["system"] for bar in data["bars"]}
    n = len(data["bars"])
    fifths = pivot["fifths"] if pivot["fifths"] is not None else 0
    tl_path = TEXT / f"{stem}.json"
    tl = json.loads(tl_path.read_text()) if tl_path.exists() else {"usable": False}
    info = {"source": "text layer" if tl["usable"] else "audiveris"}
    if tl["usable"]:
        from_textlayer(voices, tl)
    else:
        aud = merged(stem)
        if aud:
            from_audiveris(voices, read(aud, AUDIVERIS))
            renumber(voices, system)
        to_top(voices)
        ocr_path = OCR / f"{stem}.json"
        if ocr_path.exists():
            info.update(from_ocr(voices, data, json.loads(ocr_path.read_text())["lines"], system, fifths))
    OUT.mkdir(parents=True, exist_ok=True)
    xml, abc = OUT / f"{stem}.musicxml", OUT / f"{stem}.abc"
    args = (voices, pivot["keys"], pivot["clefs"], fifths, data["time"], system, n)
    xml.write_text(write_xml(*args))
    abc.write_text(write_abc(stem, *args))
    assert [tokens(v) for v in load(abc)["voices"]] == [tokens(v) for v in load(xml)["voices"]], stem
    info["review"] = sum(len(v["notes"]) for bar in data["bars"] for v in bar["voices"] if v.get("how") == "close")
    info["notes"] = sum(len(v) for v in voices.values())
    return info


def main(pages: list[Path]):
    print("| page | text from | lyrics Audiveris → out (abc) | chords Audiveris → out (abc) | OCR added | notes left for review |")
    print("|---|---|---|---|---|---|")
    for page in pages:
        stem = page.stem
        info = build(stem)
        ref = PAGES / f"{stem}.ref.abc"
        a, x, b = score(ref, merged(stem)), score(ref, OUT / f"{stem}.musicxml"), score(ref, OUT / f"{stem}.abc")
        pct = lambda r, k: r[k] if isinstance(r[k], str) else f"{r[k]:.0%}"  # noqa: E731
        ocr = f"{info.get('chords', 0)} chords, {info.get('syllables', 0)} syllables" if "chords" in info else "-"
        print(f"| {stem} | {info['source']} | {pct(a, 'lyrics')} → {pct(x, 'lyrics')} ({pct(b, 'lyrics')}) "
              f"| {pct(a, 'chords')} → {pct(x, 'chords')} ({pct(b, 'chords')}) | {ocr} | {info['review']}/{info['notes']} |", flush=True)


def selftest():
    # Audiveris text onto aligned notes; a dropped note's chord moves on; OCR chords and lyrics land by x
    voices = {0: [{"p": p, "d": 1.0, "bar": 0, "off": float(i), "ly": {}, "h": []} for i, p in enumerate((60, 62, 64, 65))]}
    aud = {"voices": [{"p": [60, 61, 62, 64, 65], "d": [1.0] * 5, "ly": [{"2": ["single", "a"]}, {}, {}, {}, {"2": ["single", "d"]}],
                       "h": [["C"], ["G7"], [], [], []]}]}
    from_audiveris(voices, aud)
    renumber(voices, {0: 0})
    assert [(n["ly"], n["h"]) for n in voices[0]] == [({"1": ["single", "a"]}, ["C"]), ({}, ["G7"]), ({}, []), ({"1": ["single", "d"]}, [])], voices
    # one 4/4 bar starting its system: notes at x 132, 216, 300, 384 once the 8-space header (clef, time) is skipped
    data = {"bars": [{"bar": 0, "system": 0, "boxes": [[-60, 100, 500, 260]], "voices": [{"notes": [[p, 1.0] for p in (60, 62, 64, 65)]}]}]}
    for nn in voices[0]:
        nn["ly"], nn["h"] = {}, []
    lines = [{"text": "Re m", "box": [130, 110, 170, 130]}, {"text": "Fa#", "box": [380, 110, 410, 130]},
             {"text": "Qué-da te", "box": [110, 270, 330, 290]}, {"text": "TITLE", "box": [100, 0, 300, 20]}]
    added = from_ocr(voices, data, lines, {0: 0}, 0)
    assert added == {"chords": 2, "syllables": 3} and [n["h"] for n in voices[0]] == [["Dm"], [], [], ["F#"]], voices
    assert [n["ly"].get("1") for n in voices[0]] == [["begin", "Qué"], ["end", "da"], ["single", "te"], None], voices
    # writers: ABC reads back as the MusicXML does, lyrics and chords included
    args = (voices, [(0, 1, 1)], {}, -1, (4, 4), {0: 0}, 1)
    d = WORK.parent / "selftest"
    d.mkdir(parents=True, exist_ok=True)
    (d / "full.musicxml").write_text(write_xml(*args))
    (d / "full.abc").write_text(write_abc("t", *args))
    x, a = load(d / "full.musicxml"), load(d / "full.abc")
    assert x == a and x["chords"] == ["Dm", "F#"] and x["lyrics"] == ["qué", "da", "te"] and x["fifths"] == -1, (x, a)
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        main([Path(p) for p in sys.argv[1:]] or sorted(p for p in PAGES.glob("*.png") if p.with_suffix(".ref.abc").exists()))
