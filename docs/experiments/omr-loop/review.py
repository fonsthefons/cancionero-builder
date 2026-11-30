"""Static review page: every bar decide.py left as a close call or changed, with the crop, the rendered result,
the alternatives and what decided it.

    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/review.py [PAGE...]   # default: every page with a .ref.abc

Reads scratch/omr/decide/<page>.json and the page image; writes scratch/omr/review/index.html with crops beside it
and renders (decide.py's, plus the decided bar when no candidate PNG shows it) in scratch/omr/render/.
"""
import hashlib
import html
import json
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from decide import OUT as DECIDE, RENDER, bar_xml, render  # noqa: E402
from full import spell  # noqa: E402
from vote import PAGES, WORK  # noqa: E402

REVIEW = WORK.parent / "review"


def names(notes: list, fifths: int) -> str:
    """'F4 1/2, rest 1' style text of [[pitch, quarters], ...]."""
    out = []
    for p, d in notes:
        step, alter, octave = spell(p, fifths) if p else ("rest", 0, "")
        out.append(f"{step}{'#' if alter > 0 else 'b' if alter < 0 else ''}{octave} {Fraction(d).limit_denominator(64)}")
    return ", ".join(out) or "(none)"


def listed(bar: dict) -> bool:
    return any(v.get("how") == "close" or v.get("decided", v["notes"]) != v["notes"] for v in bar["voices"])


def page_html(stem: str) -> tuple[str, int, int]:
    data = json.loads((DECIDE / f"{stem}.json").read_text())
    bars = data["bars"]
    fifths = Counter(r["fifths"] for r in data["readings"] if r["fifths"] is not None).most_common(1)
    fifths = fifths[0][0] if fifths else 0
    img = Image.open(PAGES / f"{stem}.png")
    todo, rows = {}, []
    for b, bar in enumerate(bars):
        if not listed(bar):
            continue
        header = "time" if b == 0 else "clef" if bar["system"] != bars[b - 1]["system"] else None
        decided = [v.get("decided", v["notes"]) for v in bar["voices"]]
        x = bar_xml(decided, fifths, data["time"], header)
        result = RENDER / f"{stem}_b{b:02d}_{hashlib.sha1(x.encode()).hexdigest()[:10]}.png"  # decide.py's naming
        todo[result] = x
        crop = None
        if bar["boxes"]:
            x0, y0, x1, y1 = bar["boxes"][0][0], bar["boxes"][0][1], bar["boxes"][-1][2], bar["boxes"][-1][3]
            crop = REVIEW / f"{stem}_b{b:02d}.png"
            img.crop((x0, y0, x1, y1)).save(crop)
        rows.append((bar, crop, result))
    render(todo)
    out, left = [f"<h2>{stem}</h2>"], 0
    for bar, crop, result in rows:
        out.append(f"<div class='bar'><h3>bar {bar['bar'] + 1} (system {bar['system'] + 1}): {', '.join(bar['doubts'])}</h3>")
        out.append(f"<div class='imgs'>{f'<figure><img src={crop.name!r}><figcaption>page</figcaption></figure>' if crop else '<p>no box</p>'}"
                   f"<figure><img src='../render/{result.name}'><figcaption>result</figcaption></figure></div>")
        for v in bar["voices"]:
            how = v.get("how", "-")
            left += len(v["notes"]) if how == "close" else 0
            changed = v.get("decided", v["notes"]) != v["notes"]
            out.append(f"<p class='{'close' if how == 'close' else 'ok'}'>voice {v['voice'] + 1}: <b>{how}</b>"
                       f"{' (changed from the vote)' if changed else ''}{' — still flagged' if how == 'close' else ''}<br>"
                       f"decided: {html.escape(names(v.get('decided', v['notes']), fifths))}</p><table>"
                       "<tr><th>candidate</th><th>readings</th><th>sum</th><th>fits</th><th>render score</th><th>render</th></tr>")
            for c in v.get("candidates", []):
                png = f"<img src='../render/{Path(c['png']).name}'>" if c.get("png") else ""
                score = "" if c.get("score") is None else f"{c['score']:.3f}"
                out.append(f"<tr><td>{html.escape(names(c['notes'], fifths))}</td><td>{', '.join(c['readings'])}</td>"
                           f"<td>{c['sum']}</td><td>{'yes' if c['fits'] else 'no'}</td><td>{score}</td><td>{png}</td></tr>")
            out.append("</table>")
        out.append("</div>")
    return "\n".join(out), len(rows), left


def main(pages: list[Path]):
    REVIEW.mkdir(parents=True, exist_ok=True)
    body, summary = [], []
    for page in pages:
        part, n, left = page_html(page.stem)
        body.append(part)
        summary.append(f"<li>{page.stem}: {n} bars listed, {left} notes still flagged</li>")
        print(f"{page.stem}: {n} bars listed, {left} notes still flagged", flush=True)
    (REVIEW / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>OMR review</title><style>body{font-family:sans-serif;margin:2em}"
        ".bar{border-top:1px solid #ccc;padding:.5em 0}.imgs{display:flex;gap:2em;align-items:flex-start}img{max-height:160px}"
        "figure{margin:0}.close{color:#b00}table{border-collapse:collapse}td,th{border:1px solid #ddd;padding:2px 6px;font-size:90%}"
        "</style><h1>Bars to review (close calls and bars decide.py changed)</h1><ul>" + "".join(summary) + "</ul>" + "\n".join(body))
    print(REVIEW / "index.html")


if __name__ == "__main__":
    main([Path(p) for p in sys.argv[1:]] or sorted(p for p in PAGES.glob("*.png") if p.with_suffix(".ref.abc").exists()))
