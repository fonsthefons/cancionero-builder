"""Lyrics and chords from a born-digital PDF's text layer, placed on its noteheads (exact, no OCR).

    /Users/fons/Documents/programs/pdf-worker/.venv/bin/python docs/experiments/omr-loop/textlayer.py [PAGE...]
    ... textlayer.py selftest

PAGE is a page stem with a source in SOURCES. Usable text layer: has text and is not a scan (no image covering
most of the page). Staves: 5 evenly spaced horizontal drawn lines. Noteheads: music-font glyphs U+E12A..E12E
(MuseScore's MScore font). Text: words of the text fonts, grouped into lines by baseline. A line whose words all
parse as chords goes to the staff below it; any other line under a staff holds lyrics of that staff, one verse
per line in top-down order ("1." prefixes dropped, "-" marks a syllable that continues). Each chord (by its left
edge) and syllable (by its centre) goes to the nearest notehead column of its system. Onsets are numbered over
the page (system, then x), which is how full.py maps them to the decided notes.
Writes scratch/omr/textlayer/<page>.json: {"usable", "why", "onsets", "chords": [{onset, text}],
"lyrics": [{verse, onset, text, hyphen}]}.
"""
import json
import re
import sys
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).parent))
from score import CHORD  # noqa: E402

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
OUT = REPO / "scratch/omr/textlayer"
ORGANO = str(REPO / "organo/Cancionero-Organo.pdf")
SOURCES = {"veni_veni": (str(REPO / "scratch/omr/printed/veni-veni-emmanuel-traditional-latin-chant.pdf"), 0),
           "organo_151_quedate": (ORGANO, 150), "organo_152_pascua": (ORGANO, 151),
           "organo_153_resucito": (ORGANO, 152), "organo_281_este_es_el_dia": (ORGANO, 280)}
HEADS = range(0xE12A, 0xE12F)


def usable(page) -> tuple[bool, str]:
    if not page.get_text().strip():
        return False, "no text"
    area = abs(page.rect)
    for img in page.get_image_info():
        if abs(pymupdf.Rect(img["bbox"]) & page.rect) > 0.8 * area:
            return False, "scan (full-page image)"
    return True, "text layer"


def hlines(page) -> list[tuple[float, float, float]]:
    """Horizontal drawn lines (x0, x1, y): staff lines are drawn per bar, lyric hyphens are ~4 pt dashes."""
    return [(min(a.x, b.x), max(a.x, b.x), a.y) for d in page.get_drawings() for kind, a, b, *_ in d["items"]
            if kind == "l" and abs(a.y - b.y) < 0.5]


def staves(lines: list) -> list[tuple[float, float]]:
    """(top, bottom) y of each staff: lines longer than 30 pt in runs of 5 (gaps under 12 pt)."""
    ys = sorted({round(y, 1) for x0, x1, y in lines if x1 - x0 > 30})
    out, run = [], []
    for y in ys:
        if run and y - run[-1] > 12:
            run = []
        run.append(y)
        if len(run) == 5:
            out.append((run[0], run[-1]))
            run = []
    return out


def glyphs(page):
    """Noteheads [(x0, x1, y)] and text words [(x0, x1, baseline, text)]."""
    heads, words = [], []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                word = []
                for ch in span["chars"] + [None]:
                    if ch and ord(ch["c"]) in HEADS:
                        heads.append((ch["bbox"][0], ch["bbox"][2], ch["origin"][1]))
                        continue
                    if ch and not ch["c"].isspace() and 0xE000 > ord(ch["c"]):
                        word.append(ch)
                        continue
                    if word:
                        text = "".join(c["c"] for c in word).replace("♯", "#").replace("♭", "b")
                        words.append((word[0]["bbox"][0], word[-1]["bbox"][2], round(word[0]["origin"][1], 1), text))
                    word = []
    return heads, words


def place(st: list, heads: list, words: list, dashes: list) -> dict:
    """Assign chords and syllables to onsets (pure: the selftest calls it). dashes: short lines (x0, x1, y)."""
    def hyphen_after(ws, i):  # a dash just above the baseline between word i and the next (or after the last)
        x1, base = ws[i][1], ws[i][2]
        nxt = ws[i + 1][0] if i + 1 < len(ws) else float("inf")
        return any(base - 6 < y < base and a >= x1 - 1 and b <= nxt + 1 for a, b, y in dashes)

    def system(y):  # the staff a notehead belongs to: nearest centre
        return min(range(len(st)), key=lambda i: abs((st[i][0] + st[i][1]) / 2 - y))

    cols = {}  # system -> sorted onset x-centres (heads within 2 pt are one column)
    for x0, x1, y in sorted(heads, key=lambda h: h[0]):
        c = cols.setdefault(system(y), [])
        if not c or (x0 + x1) / 2 - c[-1][0] > 2:
            c.append(((x0 + x1) / 2, x0))
    first, n = {}, 0
    for s in sorted(cols):
        first[s], n = n, n + len(cols[s])
    lines = {}
    for w in words:
        lines.setdefault(w[2], []).append(w)
    chords, lyrics, verse = [], [], {}
    for base in sorted(lines):
        ws = sorted(lines[base])
        texts = [t for *_, t in ws if not t.isdigit()]
        below = [i for i, (_, b) in enumerate(st) if b < base]
        above = [i for i, (t, _) in enumerate(st) if t > base]
        if not texts:  # bar numbers, time signature digits
            continue
        if all(CHORD.match(t) for t in texts) and above:
            s = above[0]
            for x0, x1, _, t in ws:
                if s in cols:
                    k = min(range(len(cols[s])), key=lambda i: abs(cols[s][i][1] - x0))
                    chords.append({"onset": first[s] + k, "text": t})
        elif below and below[-1] in cols:
            s = below[-1]
            v = verse[s] = verse.get(s, 0) + 1
            for i, (x0, x1, _, t) in enumerate(ws):
                t = re.sub(r"^\d+\.", "", t)
                if not t or t.isdigit():
                    continue
                k = min(range(len(cols[s])), key=lambda j: abs(cols[s][j][0] - (x0 + x1) / 2))
                lyrics.append({"verse": v, "onset": first[s] + k, "text": t, "hyphen": hyphen_after(ws, i)})
    return {"onsets": n, "chords": chords, "lyrics": lyrics}


def read(stem: str) -> dict:
    pdf, number = SOURCES[stem]
    with pymupdf.open(pdf) as doc:
        page = doc[number]
        ok, why = usable(page)
        if not ok:
            return {"usable": False, "why": why}
        heads, words = glyphs(page)
        lines = hlines(page)
        return {"usable": True, "why": why, **place(staves(lines), heads, words, [ln for ln in lines if ln[1] - ln[0] < 8])}


def main(stems: list[str]):
    OUT.mkdir(parents=True, exist_ok=True)
    for stem in stems:
        data = read(stem)
        (OUT / f"{stem}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
        extra = f": {data['onsets']} onsets, {len(data['chords'])} chords, {len(data['lyrics'])} syllables" if data["usable"] else ""
        print(f"{stem}: {data['why']}{extra}", flush=True)


def selftest():
    st = [(100, 120), (200, 220)]
    heads = [(10, 16, 115), (40, 46, 110), (40, 46, 118), (70, 76, 105), (10, 16, 210)]  # bar 2 stacks two heads
    words = [(10, 20, 90, "Bm"), (68, 80, 90, "F#m"), (5, 22, 140, "1.Ve"), (38, 48, 140, "ni"), (66, 80, 140, "sol"),
             (36, 50, 155, "Rex"), (8, 20, 190, "Re"), (5, 7, 191, "5"), (8, 20, 230, "tor")]
    dashes = [(28, 32, 137), (84, 88, 137), (52, 56, 155)]  # after "Ve", after the line's last "sol"; one on Rex's baseline
    out = place(st, heads, words, dashes)
    assert out["onsets"] == 4, out
    assert out["chords"] == [{"onset": 0, "text": "Bm"}, {"onset": 2, "text": "F#m"}, {"onset": 3, "text": "Re"}], out
    assert out["lyrics"] == [{"verse": 1, "onset": 0, "text": "Ve", "hyphen": True}, {"verse": 1, "onset": 1, "text": "ni", "hyphen": False},
                             {"verse": 1, "onset": 2, "text": "sol", "hyphen": True}, {"verse": 2, "onset": 1, "text": "Rex", "hyphen": False},
                             {"verse": 1, "onset": 3, "text": "tor", "hyphen": False}], out
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        main(sys.argv[1:] or sorted(SOURCES))
