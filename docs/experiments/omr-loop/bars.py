"""Bar-aware vote over the six OMR readings of a page: per bar, the voted notes, the alternatives, an image box
and doubt flags.

    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/bars.py [PAGE...]   # default: every page with a .ref.abc
    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/bars.py selftest

Readings: vote.py's homr copies (scratch/omr/vote/<page>_s080..s125.musicxml) and Audiveris (merged), each note
keeping its measure. vote.py's vote() picks the pivot and votes; every voted note takes the measure of the pivot
note it aligns with (an inserted note the previous note's). Every reading is then aligned to the voted notes, so
each bar lists what each reading put there. Time signature: of the readings' ones, the one most voted bars sum to.
Boxes: the Audiveris bar holding most of the bar's aligned notes, its stack (x) on each staff (y) in the .omr.
Doubts: split (a voted note readings disagreed on), sum (bar sum != time signature; a short first or last bar
is allowed), leap (> an octave), bar-count (readings disagree on how many bars the bar's system has).
Writes scratch/omr/bars/<page>.json; prints per page the wrong notes (vs the reference) in doubtful and clean bars.
"""
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from bisect import bisect_right
from collections import Counter
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from audiveris import OUT, merged  # noqa: E402
from score import STEP, harmony_name, load, mean_pitch  # noqa: E402
from vote import PAGES, SCALES, WORK, align, tokens, vote  # noqa: E402

BARS = WORK.parent / "bars"
AUDIVERIS = "audiveris"


def read(path: Path, name: str) -> dict:
    """score.parse_xml's notes, each with its measure index ("m"), whether it stacks on the previous one ("c"), its
    lyrics ("ly": {number: [syllabic, text]}) and the harmonies just before it ("h": norm_chord names)."""
    if path.suffix == ".mxl":
        with zipfile.ZipFile(path) as z:
            data = z.read(next(n for n in z.namelist() if not n.startswith("META-INF") and n.endswith((".xml", ".musicxml"))))
    else:
        data = path.read_bytes()
    events, key, time, starts, n, clefs = {}, None, None, [0], 0, {}
    for pi, part in enumerate(ET.fromstring(data).iter("part")):
        div, harm = 1.0, []  # harmonies wait for the next onset
        measures = part.findall("measure")
        n = max(n, len(measures))
        for mi, meas in enumerate(measures):
            if pi == 0 and mi and any(meas.find(f"print[@{a}='yes']") is not None for a in ("new-system", "new-page")):
                starts.append(mi)
            for el in meas:
                if el.tag == "attributes":
                    div = float(el.findtext("divisions") or div)
                    if key is None and el.findtext("key/fifths") is not None:
                        key = int(el.findtext("key/fifths"))
                    if time is None and el.find("time") is not None:
                        time = (int(el.findtext("time/beats")), int(el.findtext("time/beat-type")))
                    for c in el.findall("clef"):
                        clefs.setdefault((pi, int(c.get("number", "1"))), [c.findtext("sign"), int(c.findtext("line") or 0)])
                elif el.tag == "harmony":
                    harm.append(harmony_name(el))
                elif el.tag == "note":
                    if el.find("grace") is not None or not el.findtext("duration"):
                        continue
                    if el.find("rest") is not None:
                        pitch = 0
                    elif el.find("pitch") is not None:
                        p = el.find("pitch")
                        pitch = 12 * (int(p.findtext("octave")) + 1) + STEP[p.findtext("step")] + round(float(p.findtext("alter") or 0))
                    else:
                        continue
                    ev = events.setdefault((pi, int(el.findtext("staff", "1")), int(el.findtext("voice", "1"))), [])
                    if el.find("chord") is not None and ev:
                        ev[-1][0].append(pitch)
                        continue
                    ly = {lyr.get("number", "1"): [lyr.findtext("syllabic", "single"), "".join(t.text or "" for t in lyr.findall("text"))]
                          for lyr in el.findall("lyric")}
                    ev.append(([pitch], round(float(el.findtext("duration")) / div, 4), mi, ly, harm))
                    harm = []
    voices, keys = [], []
    for k in sorted(events):
        v = {"p": [], "d": [], "m": [], "c": [], "ly": [], "h": []}
        for ps, d, mi, ly, h in events[k]:
            for i, p in enumerate(sorted(ps)):
                v["p"].append(p), v["d"].append(d), v["m"].append(mi), v["c"].append(i > 0)
                v["ly"].append({} if i else ly), v["h"].append([] if i else h)
        if v["p"]:
            voices.append(v)
            keys.append(k)
    # keys: (part, staff, voice) per voice; clefs: (part, staff) -> [sign, line]
    return {"name": name, "voices": voices, "fifths": key, "time": time, "systems": starts, "n": n, "keys": keys, "clefs": clefs}


def readings(stem: str) -> list[dict]:
    paths = [(WORK / f"{stem}_s{round(s * 100):03d}.musicxml", f"s{round(s * 100):03d}") for s in SCALES]
    paths = [(p, n) for p, n in paths if p.exists()] + ([(merged(stem), AUDIVERIS)] if merged(stem) else [])
    out = []
    for p, name in paths:
        out.append(read(p, name))
        assert [tokens(v) for v in out[-1]["voices"]] == [tokens(v) for v in load(p)["voices"]], p  # same notes as score.py
    return out


def omr_boxes(stem: str, page: Path) -> list | None:
    """Per Audiveris bar (stacks in system order), per staff: [x0, y0, x1, y1] in page pixels, y padded by two
    staff spaces for ledger notes."""
    path = OUT / f"{stem}.omr"
    if not path.exists():
        return None
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith(".xml") and n.startswith("sheet#"))))
    k = Image.open(page).width / float(root.find("picture").get("width"))
    pad = 2 * float(root.find("scale/interline").get("main"))
    boxes = []
    for system in root.iter("system"):
        staves = []
        for staff in system.iter("staff"):
            lines = staff.findall("lines/line")
            staves.append((min(float(p.get("y")) for p in lines[0].findall("point")) - pad,
                           max(float(p.get("y")) for p in lines[-1].findall("point")) + pad))
        for st in system.findall("stack"):
            x0, x1 = float(st.get("left")), float(st.get("right"))
            boxes.append([[round(c * k) for c in (x0, y0, x1, y1)] for y0, y1 in staves])
    return boxes or None


def pair_idx(a: dict, b: dict) -> list:
    """For each voice of a, the index of b's voice nearest in mean pitch (or None), as vote.pair pairs them."""
    free, out = list(range(len(b["voices"]))), []
    for v in a["voices"]:
        j = min(free, key=lambda i: abs(mean_pitch(b["voices"][i]) - mean_pitch(v)), default=None)
        if j is not None:
            free.remove(j)
        out.append(j)
    return out


def carry(src: list, dst: list, m: list) -> list:
    """For each dst token, m of the src token it aligns with; an inserted token takes the previous one's."""
    out, last = [None] * len(dst), m[0] if m else 0
    for i, j in align(src, dst):
        if i is not None:
            last = m[i]
        if j is not None:
            out[j] = last
    return out


def build(rs: list[dict], ref: dict | None = None, boxes: list | None = None) -> dict:
    voted, flags = vote(rs)
    piv = next(r for r in rs if r["name"] == voted["name"])
    for pv, vv in zip(piv["voices"], voted["voices"]):
        vv["m"] = carry(tokens(pv), tokens(vv), pv["m"])
        vv["c"] = [False] * len(vv["p"])  # chord continuation: the pivot note's; an inserted note starts an onset
        for i, j in align(tokens(pv), tokens(vv)):
            if i is not None and j is not None:
                vv["c"][j] = pv["c"][i]
    n = piv["n"]
    system = [bisect_right(piv["systems"], b) - 1 for b in range(n)]
    # every reading's notes placed in the voted bars
    placed = {}  # (reading, voted voice) -> (tokens, voted bar per token, reading measure per token)
    for r in rs:
        for vi, j in enumerate(pair_idx(piv, r)):
            if j is not None:
                rv, vv = r["voices"][j], voted["voices"][vi]
                placed[r["name"], vi] = (tokens(rv), carry(tokens(vv), tokens(rv), vv["m"]), rv["m"])
    # time signature: the readings' one that most voted bars sum to
    sums = {}  # (bar, voice) -> sum of onsets
    for vi, vv in enumerate(voted["voices"]):
        for d, m, c in zip(vv["d"], vv["m"], vv["c"]):
            if not c:
                sums[m, vi] = sums.get((m, vi), 0) + d
    times = Counter(r["time"] for r in rs if r["time"])
    fits = {t: sum(abs(s - 4 * t[0] / t[1]) < 1e-3 for s in sums.values()) for t in times}
    time = max(fits, key=lambda t: (fits[t], times[t]), default=None)
    full = 4 * time[0] / time[1] if time else None
    # bar-count per pivot system: each reading's measures placed in the system's bars
    seen = {}  # (reading, system) -> reading measures
    for (name, _), (_, bars, ms) in placed.items():
        for b, m in zip(bars, ms):
            seen.setdefault((name, system[b]), set()).add(m)
    width = Counter(system)
    bad_systems = {s for (name, s), ms in seen.items() if len(ms) != width[s]}
    # leaps between consecutive sounding onsets
    leaps = set()
    for vv in voted["voices"]:
        prev = None
        for p, m, c in zip(vv["p"], vv["m"], vv["c"]):
            if p and not c:
                if prev and abs(p - prev) > 12:
                    leaps.add(m)
                prev = p
    # Audiveris bar per voted bar: the one most of its notes align with
    aud_bar = {}
    aud = next((r for r in rs if r["name"] == AUDIVERIS), None)
    if aud and boxes:
        votes = {}
        for vi, j in enumerate(pair_idx(voted, aud)):
            if j is not None:
                av, vv = aud["voices"][j], voted["voices"][vi]
                for b, a in zip(vv["m"], carry(tokens(av), tokens(vv), av["m"])):
                    votes.setdefault(b, Counter())[a] += 1
        aud_bar = {b: c.most_common(1)[0][0] for b, c in votes.items()}
    # wrong notes against the reference, per voted bar
    wrong, missing = Counter(), Counter()
    if ref:
        for ri, vi in enumerate(pair_idx(ref, voted)):
            r = tokens(ref["voices"][ri])
            if vi is None:
                missing[0] += len(r)
                continue
            vv = voted["voices"][vi]
            c, last = tokens(vv), vv["m"][0] if vv["m"] else 0
            for a, b in align(r, c):
                if b is None:
                    missing[last] += 1
                    continue
                last = vv["m"][b]
                wrong[last] += a is None or r[a] != c[b]
    out_bars = []
    for b in range(n):
        voices, doubts = [], []
        for vi, vv in enumerate(voted["voices"]):
            ks = [k for k, m in enumerate(vv["m"]) if m == b]
            alts = {}
            for r in rs:
                toks, bars, _ = placed.get((r["name"], vi), ([], [], []))
                alts.setdefault(tuple(t for t, x in zip(toks, bars) if x == b), []).append(r["name"])
            if not ks and alts.keys() == {()}:
                continue
            agreed = all(flags[vi][k] for k in ks)
            voices.append({"voice": vi, "notes": [list(tokens(vv)[k]) for k in ks], "agreed": agreed,
                           "alternatives": [{"notes": [list(t) for t in seq], "readings": names} for seq, names in alts.items()]})
            if not agreed and "split" not in doubts:
                doubts.append("split")
            s = sums.get((b, vi))
            if full and s is not None and abs(s - full) > 1e-3 and not (s < full and b in (0, n - 1)) and "sum" not in doubts:
                doubts.append("sum")
        if b in leaps:
            doubts.append("leap")
        if system[b] in bad_systems:
            doubts.append("bar-count")
        bar = {"bar": b, "system": system[b], "doubts": doubts, "audiveris_bar": aud_bar.get(b),
               "boxes": boxes[aud_bar[b]] if b in aud_bar and aud_bar[b] < len(boxes) else None, "voices": voices}
        if ref:
            bar["wrong"], bar["missing"] = wrong[b], missing[b]
        out_bars.append(bar)
    return {"pivot": piv["name"], "time": time, "time_fits": {f"{t[0]}/{t[1]}": k for t, k in fits.items()},
            "readings": [{"name": r["name"], "fifths": r["fifths"], "time": r["time"], "bars": r["n"], "systems": r["systems"]} for r in rs],
            "bars": out_bars}


def main(pages: list[Path]):
    BARS.mkdir(parents=True, exist_ok=True)
    for page in pages:
        stem = page.stem
        rs = readings(stem)
        boxes = omr_boxes(stem, PAGES / f"{stem}.png")
        aud = next((r for r in rs if r["name"] == AUDIVERIS), None)
        refp = PAGES / f"{stem}.ref.abc"
        data = build(rs, load(refp) if refp.exists() else None, boxes)
        (BARS / f"{stem}.json").write_text(json.dumps({"page": stem, **data}, indent=1))
        bars = data["bars"]
        doubt = [b for b in bars if b["doubts"]]
        kinds = Counter(d for b in bars for d in b["doubts"])
        notes = lambda bs: sum(len(v["notes"]) for b in bs for v in b["voices"])  # noqa: E731
        bad = lambda bs: sum(b.get("wrong", 0) + b.get("missing", 0) for b in bs)  # noqa: E731
        clean = [b for b in bars if not b["doubts"]]
        boxed = sum(b["boxes"] is not None for b in bars)
        stacks = "no .omr" if boxes is None else f".omr {len(boxes)} stacks / Audiveris {aud['n'] if aud else '-'} bars"
        print(f"{stem}: bars {len(bars)}, doubtful {len(doubt)} {dict(kinds)}; wrong+missing in doubtful "
              f"{bad(doubt)}/{notes(doubt)} notes, in clean {bad(clean)}/{notes(clean)}; time {data['time']} "
              f"{data['time_fits']} (pivot {data['pivot']}); boxes {boxed}/{len(bars)} ({stacks})", flush=True)


def selftest():
    # read(): measure, chord flag and system starts, same notes as score.py
    d = WORK.parent / "selftest"
    d.mkdir(parents=True, exist_ok=True)
    x = d / "bars.musicxml"
    note = "<note>{}<pitch><step>{}</step><octave>4</octave></pitch><duration>1</duration><voice>1</voice>{}</note>"
    lyric = "<lyric number='2'><syllabic>begin</syllabic><text>Ve</text></lyric>"
    harmony = "<harmony><root><root-step>F</root-step><root-alter>1</root-alter></root><kind>minor</kind></harmony>"
    x.write_text("<score-partwise><part id='P1'><measure><attributes><divisions>1</divisions><time><beats>2</beats>"
                 "<beat-type>4</beat-type></time></attributes>" + note.format("", "C", lyric) + note.format("<chord/>", "E", "")
                 + harmony + note.format("", "D", "") + "</measure><measure><print new-system='yes'/>" + note.format("", "F", "")
                 + "</measure></part></score-partwise>")
    r = read(x, "x")
    assert r["voices"] == [{"p": [60, 64, 62, 65], "d": [1, 1, 1, 1], "m": [0, 0, 0, 1], "c": [False, True, False, False],
                            "ly": [{"2": ["begin", "Ve"]}, {}, {}, {}], "h": [[], [], ["F#m"], []]}], r
    assert (r["systems"], r["n"], r["time"], r["keys"]) == ([0, 1], 2, (2, 4), [(0, 1, 1)]) and r["voices"][0]["p"] == load(x)["voices"][0]["p"]
    # an inserted note takes the previous note's bar
    A, B, X = (60, 1), (62, 1), (70, 1)
    assert carry([A, B], [A, X, B], [0, 1]) == [0, 0, 1]

    def reading(name, bars, time, systems):
        toks = [(t, m) for m, bar in enumerate(bars) for t in bar]
        v = {"p": [t[0] for t, _ in toks], "d": [t[1] for t, _ in toks], "m": [m for _, m in toks], "c": [False] * len(toks)}
        return {"name": name, "voices": [v], "fifths": 0, "time": time, "systems": systems, "n": len(bars)}

    # a: pickup, 2/4 bars, a leap to F5 in bar 2, an overfull bar 3, a short last bar; b (Audiveris) splits bar 1
    a = reading("a", [[(60, 1)], [(62, 1), (64, 1)], [(64, 1), (77, 1)], [(67, 1), (65, 2)], [(60, 1)]], (2, 4), [0, 3])
    b = reading(AUDIVERIS, [[(60, 1)], [(62, 1)], [(64, 1)], [(64, 1), (65, 1)], [(67, 1), (65, 2)], [(60, 1)]], (3, 4), [0, 4])
    boxes = [[[k, 0, k + 1, 1]] for k in range(6)]
    ref = {"voices": [{"p": b["voices"][0]["p"], "d": b["voices"][0]["d"]}]}
    out = build([a, b], ref, boxes)
    assert out["pivot"] == "a" and out["time"] == (2, 4) and out["time_fits"] == {"2/4": 2, "3/4": 1}, out
    assert [x["doubts"] for x in out["bars"]] == [["bar-count"], ["bar-count"], ["split", "leap", "bar-count"], ["sum"], []], out["bars"]
    bar2 = out["bars"][2]["voices"][0]
    assert bar2["notes"] == [[64, 1], [77, 1]] and not bar2["agreed"]
    assert bar2["alternatives"] == [{"notes": [[64, 1], [77, 1]], "readings": ["a"]}, {"notes": [[64, 1], [65, 1]], "readings": [AUDIVERIS]}]
    assert out["bars"][1]["voices"][0]["alternatives"] == [{"notes": [[62, 1], [64, 1]], "readings": ["a", AUDIVERIS]}]
    assert out["bars"][3]["boxes"] == boxes[4] and out["bars"][1]["audiveris_bar"] in (1, 2)
    assert [x["wrong"] for x in out["bars"]] == [0, 0, 1, 0, 0]
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        main([Path(p) for p in sys.argv[1:]] or sorted(p for p in PAGES.glob("*.png") if p.with_suffix(".ref.abc").exists()))
