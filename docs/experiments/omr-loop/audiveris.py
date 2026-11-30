"""Audiveris on the test pages, then score.py against each page's hand-made reference.

    .venv/bin/python audiveris.py [PAGE.png ...]   # default: every scratch/omr/pages/*.png with a .ref.abc

Pages already converted (out/<name>.mxl exists) are not run again; delete the .mxl to redo one.
"""
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score import score  # noqa: E402

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
PAGES = REPO / "scratch/omr/pages"
OUT = REPO / "scratch/omr/audiveris/out"
APP = Path("/Applications/Audiveris.app/Contents/MacOS/Audiveris")
# Audiveris's own settings folder; OCR needs the full tesseract-ocr/tessdata files (spa, lat, eng), not _fast
TESSDATA = Path.home() / "Library/Application Support/AudiverisLtd/audiveris/tessdata"


def convert(page: Path) -> float:
    """Run Audiveris on one page; seconds taken (0 if already done)."""
    if (OUT / f"{page.stem}.mxl").exists() or list(OUT.glob(f"{page.stem}.mvt*.mxl")):
        return 0.0
    started = time.monotonic()
    subprocess.run([str(APP), "-batch", "-export",
                    "-option", "org.audiveris.omr.text.Language.defaultSpecification=spa+lat",
                    "-output", str(OUT), str(page)],
                   env={**os.environ, "TESSDATA_PREFIX": str(TESSDATA)},
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.monotonic() - started


def merged(name: str) -> Path | None:
    """The page's MusicXML. Audiveris splits a page into movements (<name>.mvt1.mxl, ...) at an indented
    system; those are joined part by part into <name>.musicxml."""
    single = OUT / f"{name}.mxl"
    if single.exists():
        return single
    mvts = sorted(OUT.glob(f"{name}.mvt*.mxl"), key=lambda p: int(p.suffixes[-2][4:]))
    if not mvts:
        return None
    roots = []
    for mvt in mvts:
        with zipfile.ZipFile(mvt) as z:
            inner = next(n for n in z.namelist() if not n.startswith("META-INF") and n.endswith(".xml"))
            roots.append(ET.fromstring(z.read(inner)))
    first = roots[0]
    for other in roots[1:]:
        for part, extra in zip(first.findall("part"), other.findall("part")):
            part.extend(extra.findall("measure"))
    target = OUT / f"{name}.musicxml"
    ET.ElementTree(first).write(target, encoding="utf-8", xml_declaration=True)
    return target


def fmt(value) -> str:
    return "–" if value is None else f"{value:.0%}" if isinstance(value, float) else str(value)


def main(pages: list[Path]):
    print("| page | notes ref/got | pitch | duration | key | time | lyrics | chords | seconds |")
    print("|---|---|---|---|---|---|---|---|---|")
    for page in pages:
        seconds = convert(page)
        mxl = merged(page.stem)
        if mxl is None:
            print(f"| {page.stem} | Audiveris failed | | | | | | | {seconds:.0f} |")
            continue
        r = score(PAGES / f"{page.stem}.ref.abc", mxl)
        print(f"| {page.stem} | {r['notes_ref']}/{r['notes_cand']} | {fmt(r['pitch'])} | {fmt(r['duration'])} "
              f"| {fmt(r['key'])} | {fmt(r['time'])} | {fmt(r['lyrics'])} | {fmt(r['chords'])} | {seconds:.0f} |")


if __name__ == "__main__":
    args = [Path(a) for a in sys.argv[1:]]
    main(args or sorted(p for p in PAGES.glob("*.png") if (PAGES / f"{p.stem}.ref.abc").exists()))
