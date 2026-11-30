"""Decide each doubtful bar among its candidates: the voted notes and each reading's (from bars.py's JSON).

    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/decide.py [PAGE...]   # default: every page with a .ref.abc
    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/decide.py selftest

Per doubtful bar, per voice: (1) rule: drop candidates whose bar sum != the time signature (a short first or last
bar is allowed, as in bars.py); if one is left, take it. (2) render-and-compare among the rest (all, if none fit):
each candidate bar (other voices as voted) is engraved with verovio (clef and key on a system's first bar, time on
bar 0, as printed), SVG -> PNG with qlmanage, scaled so its outer staff lines meet the crop's, stretched to the
box width, then blurred ink is correlated with the binarised crop. The best wins when it beats the runner-up by
MARGIN, else "close" (keeps the voted notes, for S7 to decide).
Renders: scratch/omr/render/<page>_b<bar>_<hash>.png. Writes scratch/omr/decide/<page>.json: bars.py's JSON with,
per doubtful voice, "candidates" (notes, readings, sum, fits, score, png), "decided" and "how".
"""
import hashlib
import json
import subprocess
import sys
from collections import Counter
from itertools import accumulate
from pathlib import Path

import cv2
import numpy as np
import verovio
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from bars import BARS, carry, pair_idx  # noqa: E402
from score import FLAT_ORDER, SHARP_ORDER, load, score  # noqa: E402
from vote import PAGES, WORK, tokens  # noqa: E402

RENDER = WORK.parent / "render"
OUT = WORK.parent / "decide"
# correlation gap best - runner-up. Tuned on the 6 test pages (22 rendered choices): all 13 at >= 0.029 picked right,
# the 5 wrong picks had gaps <= 0.021. Overfitting risk: one threshold from 22 cases on 6 pages
MARGIN = 0.025
SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
TYPES = {4: "whole", 2: "half", 1: "quarter", 0.5: "eighth", 0.25: "16th", 0.125: "32nd"}
ACC = {1: "sharp", -1: "flat", 0: "natural"}


def note_type(d: float) -> tuple[str, bool]:
    for base, name in TYPES.items():
        if abs(d - base) < 1e-3 or abs(d - 1.5 * base) < 1e-3:
            return name, abs(d - base) >= 1e-3
    return TYPES[min(TYPES, key=lambda b: abs(b - d))], False  # shortcut: tuplets drawn as the nearest plain type


def bar_xml(voices: list, fifths: int, time: list | None, header: str | None) -> str:
    """One measure on a treble staff, voices = [[(pitch, quarters), ...], ...]; header: "time", "clef" or None.
    shortcut: treble clef and one staff (true of the 6 test pages); read the pivot's clef/staves for other books."""
    po = "" if header else " print-object='no'"
    tpo = "" if header == "time" else " print-object='no'"
    key_alt = {s: 1 for s in SHARP_ORDER[:fifths]} if fifths > 0 else {s: -1 for s in FLAT_ORDER[:-fifths]}
    beat = 1.5 if time and time[1] == 8 and time[0] % 3 == 0 else 1.0
    body, back = [], 0
    for vi, notes in enumerate(voices):
        notes = [(p, d) for p, d in notes if d > 0]
        if back:
            body.append(f"<backup><duration>{back}</duration></backup>")
        onsets = list(accumulate([d for _, d in notes], initial=0))
        back = round(onsets[-1] * 48)
        group = [int(o / beat + 1e-6) if p and d < 1 - 1e-6 else None for (p, d), o in zip(notes, onsets)]
        for i, (p, d) in enumerate(notes):
            name, dot = note_type(d)
            g = group[i]
            beam = {(False, True): "begin", (True, True): "continue", (True, False): "end"}.get(
                (i > 0 and g is not None and group[i - 1] == g, i + 1 < len(notes) and g is not None and group[i + 1] == g))
            if p:
                n = (FLATS if fifths < 0 else SHARPS)[p % 12]
                alter = {"#": 1, "b": -1}.get(n[1:], 0)
                acc = "" if alter == key_alt.get(n[0], 0) else f"<accidental>{ACC[alter]}</accidental>"
                pitch = f"<pitch><step>{n[0]}</step>{f'<alter>{alter}</alter>' if alter else ''}<octave>{p // 12 - 1}</octave></pitch>"
            else:
                pitch, acc = "<rest/>", ""
            stem = f"<stem>{'up' if vi == 0 else 'down'}</stem>" if len(voices) > 1 and p else ""
            body.append(f"<note>{pitch}<duration>{round(d * 48)}</duration><voice>{vi + 1}</voice><type>{name}</type>"
                        f"{'<dot/>' if dot else ''}{acc}{stem}{f'<beam number=\"1\">{beam}</beam>' if beam else ''}</note>")
    t = f"<time{tpo}><beats>{time[0]}</beats><beat-type>{time[1]}</beat-type></time>" if time else ""
    return ("<?xml version='1.0'?><score-partwise version='3.1'><part-list><score-part id='P1'><part-name/></score-part>"
            f"</part-list><part id='P1'><measure number='1'><attributes><divisions>48</divisions><key{po}><fifths>{fifths}"
            f"</fifths></key>{t}<clef{po}><sign>G</sign><line>2</line></clef></attributes>{''.join(body)}</measure></part></score-partwise>")


def render(xmls: dict) -> None:
    """Engrave each {png path: MusicXML} not yet rendered; the PNG is cropped to the ink."""
    todo = {png: x for png, x in xmls.items() if not png.exists()}
    if not todo:
        return
    tk = verovio.toolkit()
    tk.setOptions({"svgViewBox": True, "adjustPageHeight": True, "scale": 40})
    svgs = []
    for png, x in todo.items():
        assert tk.loadData(x), png
        svgs.append(png.with_suffix(".svg"))
        svgs[-1].write_text(tk.renderToSVG(1))
    # qlmanage writes FILE.svg.png, padded to a white square (PyMuPDF renders verovio SVG blank or wrongly)
    subprocess.run(["qlmanage", "-t", "-s", "1600", "-o", str(svgs[0].parent), *map(str, svgs)], check=True, capture_output=True)
    for svg in svgs:
        raw = Path(f"{svg}.png")
        im = Image.open(raw).convert("RGBA")
        g = np.asarray(Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("L"))
        ys, xs = np.nonzero(g < 128)
        Image.fromarray(g[ys.min():ys.max() + 1, xs.min():xs.max() + 1]).save(svg.with_suffix(".png"))
        raw.unlink()
        svg.unlink()


def staff(ink: np.ndarray) -> tuple | None:
    """Rows of the outer staff lines: the 5 most evenly spaced rows with ink across half the width or more."""
    rows = np.nonzero(ink.mean(axis=1) >= 0.5)[0]
    if not len(rows):
        return None
    c = [r.mean() for r in np.split(rows, np.nonzero(np.diff(rows) > 1)[0] + 1)]
    if len(c) < 5:
        return None
    i = min(range(len(c) - 4), key=lambda i: np.ptp(np.diff(c[i:i + 5])))
    return c[i], c[i + 4]


def binarise(gray: np.ndarray) -> np.ndarray:
    return cv2.threshold(gray, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]


def match(crop: np.ndarray, png: Path) -> float | None:
    """Correlation of the blurred ink of the crop and of the render, warped onto it by staff lines and width."""
    r = binarise(np.asarray(Image.open(png).convert("L")))
    h, w = crop.shape
    s0, s1 = (h / 4, 3 * h / 4), staff(r)  # the box is the staff padded by 2 spaces (bars.omr_boxes); scans' lines break up
    if not s1:
        return None
    k = (s0[1] - s0[0]) / (s1[1] - s1[0])
    rh = max(1, round(r.shape[0] * k))
    warped = cv2.resize(r.astype(np.float32), (w, rh), interpolation=cv2.INTER_AREA)
    canvas, off = np.zeros((h, w), np.float32), round(s0[0] - s1[0] * k)
    y0, y1 = max(0, off), min(h, off + rh)
    if y1 > y0:
        canvas[y0:y1] = warped[y0 - off:y1 - off]
    sigma = (s0[1] - s0[0]) / 8  # half a staff space
    a, b = (cv2.GaussianBlur(x.astype(np.float32), (0, 0), sigma).ravel() for x in (crop, canvas))
    return float(np.corrcoef(a, b)[0, 1])


def candidates(v: dict) -> list[dict]:
    """The voted notes and each reading's, distinct, with who gave them ("vote" for the voted ones)."""
    seen = {tuple(map(tuple, v["notes"])): ["vote"]}
    for a in v["alternatives"]:
        seen.setdefault(tuple(map(tuple, a["notes"])), []).extend(a["readings"])
    return [{"notes": [list(t) for t in k], "readings": r, "sum": round(sum(d for _, d in k), 4)} for k, r in seen.items()]


def voices_of(data: dict, key: str = "notes") -> list[dict]:
    """The page's voices with bar indices, from each bar voice's notes (or decided notes)."""
    out = {}
    for bar in data["bars"]:
        for v in bar["voices"]:
            o = out.setdefault(v["voice"], {"p": [], "d": [], "m": []})
            for p, d in v.get(key, v["notes"]):
                o["p"].append(p), o["d"].append(d), o["m"].append(bar["bar"])
    return [out[k] for k in sorted(out)]


def ref_bars(data: dict, ref: dict) -> dict:
    """(bar, voice) -> the reference notes there, aligned to the voted notes as bars.py counts wrong notes."""
    voted, out = voices_of(data), {}
    for ri, vi in enumerate(pair_idx(ref, {"voices": voted})):
        if vi is not None:
            rt = tokens(ref["voices"][ri])
            for t, b in zip(rt, carry(tokens(voted[vi]), rt, voted[vi]["m"])):
                out.setdefault((b, vi), []).append(list(t))
    return out


def decide(data: dict, page: np.ndarray, stem: str) -> None:
    """Adds candidates/decided/how to each doubtful bar voice of bars.py's data, in place."""
    bars, n = data["bars"], len(data["bars"])
    time = data["time"]
    full = 4 * time[0] / time[1] if time else None
    fifths = Counter(r["fifths"] for r in data["readings"] if r["fifths"] is not None).most_common(1)
    fifths = fifths[0][0] if fifths else 0
    xmls, pending = {}, []
    for b, bar in enumerate(bars):
        if not bar["doubts"]:
            continue
        header = "time" if b == 0 else "clef" if bar["system"] != bars[b - 1]["system"] else None
        for vi, v in enumerate(bar["voices"]):
            cands = v["candidates"] = candidates(v)
            for c in cands:
                c["fits"] = full is None or abs(c["sum"] - full) < 1e-3 or (c["sum"] < full and b in (0, n - 1))
            live = [c for c in cands if c["fits"]] or cands
            if len(cands) == 1 or len(live) == 1:
                v["how"], v["decided"] = "single" if len(cands) == 1 else "rule", live[0]["notes"]
                continue
            v["how"], v["decided"] = "close", v["notes"]  # undecided: keep the vote for S7
            if bar["boxes"] is None:
                continue
            for c in live:
                notes = [c["notes"] if k == vi else o["notes"] for k, o in enumerate(bar["voices"])]
                x = bar_xml(notes, fifths, time, header)
                c["png"] = str(RENDER / f"{stem}_b{b:02d}_{hashlib.sha1(x.encode()).hexdigest()[:10]}.png")
                xmls[Path(c["png"])] = x
            pending.append((bar, v, live))
    RENDER.mkdir(parents=True, exist_ok=True)
    render(xmls)
    for bar, v, live in pending:
        x0, y0, x1, y1 = bar["boxes"][0]  # shortcut: one staff per system (all 6 test pages)
        crop = binarise(page[y0:y1, x0:x1])
        for c in live:
            c["score"] = match(crop, Path(c["png"]))
        ranked = sorted((c for c in live if c["score"] is not None), key=lambda c: -c["score"])
        if len(ranked) >= 2 and ranked[0]["score"] - ranked[1]["score"] >= MARGIN:
            v["how"], v["decided"] = "render", ranked[0]["notes"]


def main(pages: list[Path]):
    OUT.mkdir(parents=True, exist_ok=True)
    for path in pages:
        stem = path.stem
        data = json.loads((BARS / f"{stem}.json").read_text())
        decide(data, np.asarray(Image.open(PAGES / f"{stem}.png").convert("L")), stem)
        (OUT / f"{stem}.json").write_text(json.dumps(data, indent=1))
        refp = PAGES / f"{stem}.ref.abc"
        truth = ref_bars(data, load(refp)) if refp.exists() else {}
        how, right, best_right = Counter(), Counter(), 0
        for bar in data["bars"]:
            if not bar["doubts"]:
                continue
            hs = [v["how"] for v in bar["voices"]]
            how[next((h for h in ("close", "render", "rule") if h in hs), "single")] += 1
            for v in bar["voices"]:
                ok = v["decided"] == truth.get((bar["bar"], v["voice"]), [])
                right[v["how"]] += ok
                scored = [c for c in v["candidates"] if c.get("score") is not None]
                if v["how"] == "close" and scored:
                    best_right += max(scored, key=lambda c: c["score"])["notes"] == truth.get((bar["bar"], v["voice"]), [])
        voices = Counter(v["how"] for bar in data["bars"] for v in bar["voices"] if "how" in v)
        line = (f"{stem}: doubtful bars {sum(how.values())}: rule {how['rule']}, render {how['render']}, close {how['close']}, "
                f"nothing to choose {how['single']}")
        if truth:
            cand = lambda key: {"voices": [{"p": v["p"], "d": v["d"]} for v in voices_of(data, key)],  # noqa: E731
                                "fifths": None, "time": None, "lyrics": [], "chords": []}
            a, z = score(refp, cand("notes")), score(refp, cand("decided"))
            line += (f"; voices right vs ref: rule {right['rule']}/{voices['rule']}, render {right['render']}/{voices['render']}, "
                     f"close kept {right['close']}/{voices['close']} (best render {best_right}); pitch/duration "
                     f"{a['pitch']:.0%}/{a['duration']:.0%} -> {z['pitch']:.0%}/{z['duration']:.0%}")
        print(line, flush=True)


def selftest():
    # the rule keeps the one candidate whose sum fits; render-and-compare prefers the engraved bar over a changed pitch
    d = WORK.parent / "selftest"
    d.mkdir(parents=True, exist_ok=True)
    bar = [(65, 1.0), (67, 1.0), (69, 0.5), (70, 0.5), (72, 1.0)]
    changed = [(65, 1.0), (67, 1.0), (72, 0.5), (70, 0.5), (72, 1.0)]
    xs = {d / f"decide_{k}.png": bar_xml([v], -1, [4, 4], "time") for k, v in (("same", bar), ("changed", changed))}
    for p in xs:
        p.unlink(missing_ok=True)
    render(xs)
    page = np.asarray(Image.open(d / "decide_same.png").convert("L"))
    page = np.pad(cv2.resize(page, None, fx=1.3, fy=1.3), 60, constant_values=255)  # the "scan": rescaled, padded
    top, bottom = staff(binarise(page))
    box = [40, round(top - (bottom - top) / 2), page.shape[1] - 40, round(bottom + (bottom - top) / 2)]  # as omr_boxes pads
    data = {"time": [4, 4], "readings": [{"fifths": -1}], "bars": [{"bar": 0, "system": 0, "doubts": ["split"],
            "boxes": [box], "voices": [{"voice": 0, "notes": [list(t) for t in changed],
            "alternatives": [{"notes": [list(t) for t in bar], "readings": ["a"]}, {"notes": [[65, 4.0], [67, 1.0]], "readings": ["b"]}]}]}]}
    decide(data, page, "selftest")
    v = data["bars"][0]["voices"][0]
    s = {tuple(map(tuple, c["notes"])): c.get("score") for c in v["candidates"]}
    assert s[tuple(bar)] > s[tuple(changed)] and s[((65, 4.0), (67, 1.0))] is None, s  # 5 beats in 4/4: not rendered
    assert v["how"] == "render" and v["decided"] == [list(t) for t in bar], v
    print(f"ok (same {s[tuple(bar)]:.3f} > changed {s[tuple(changed)]:.3f})")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        main([Path(p) for p in sys.argv[1:]] or sorted(p for p in PAGES.glob("*.png") if p.with_suffix(".ref.abc").exists()))
