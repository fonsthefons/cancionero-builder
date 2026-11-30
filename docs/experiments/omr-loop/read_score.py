"""Read one printed score page → ABC (for abcjs) + MusicXML, with the omr-loop.

    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/read_score.py FILE [--page N] [--out DIR]

FILE: PNG/JPG/WEBP, or a PDF (--page, from 1). Steps: Audiveris, homr ×5 sizes, vote by bar, decide doubtful bars
(rules + render-and-compare), OCR for chords/lyrics, full score. Writes DIR/<name>.abc and DIR/<name>.musicxml.
The page's work files are named <name>-<hash of the image>, so a changed file is read again, an unchanged one is not.
The free-VLM step (choose.py) is skipped: its answers don't reach the output yet.
"""
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import audiveris  # noqa: E402
import bars  # noqa: E402
import decide  # noqa: E402
import full  # noqa: E402
from vote import PAGES, SCALES, homr  # noqa: E402

HERE = Path(__file__).parent
REPO = HERE.parents[2]
AI_PY = Path("/Users/fons/Documents/programs/pdf-worker/.venv/bin/python")
UPSCALE = Path("/Users/fons/Documents/programs/random-tools/image-tools/tools/upscale/upscale.py")


def page_png(src: Path, page: int) -> Path:
    """The input as a PNG in scratch/omr/pages/, named after the file and its content."""
    PAGES.mkdir(parents=True, exist_ok=True)
    tmp = PAGES / "_incoming.png"
    if src.suffix.lower() == ".pdf":
        subprocess.run([str(AI_PY), str(HERE / "pdf_page.py"), str(src), str(page), str(tmp)], check=True)
        name = f"{src.stem}-p{page}"
    else:
        # small web images read badly (staff-line gap must be ~20 px): enlarge by a whole factor (768 px -> 3x,
        # as tested). Not wider ones: enlarging the 1754 px organ page cost 9 points of duration and 11 of chords.
        subprocess.run([sys.executable, str(UPSCALE), str(src), str(tmp), "--min-width", "1700"], check=True)
        Image.open(tmp).convert("RGB").save(tmp)
        name = src.stem
    name = re.sub(r"[^\w-]+", "_", name).strip("_") or "score"
    png = PAGES / f"{name}-{hashlib.sha1(tmp.read_bytes()).hexdigest()[:8]}.png"
    tmp.replace(png)
    return png


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--out", type=Path, default=REPO / "scratch/scores")
    a = ap.parse_args()
    if not audiveris.APP.exists():
        sys.exit(f"Audiveris is not installed: no {audiveris.APP} (see docs/experiments/omr-loop/README.md).")
    png =page_png(a.file.expanduser().resolve(), a.page)
    print(f"Page image: {png}", flush=True)
    print("Audiveris…", flush=True)
    audiveris.convert(png)
    if audiveris.merged(png.stem) is None:
        sys.exit("Audiveris could not read this page.")
    for s in SCALES:
        print(f"homr at {s}×…", flush=True)
        homr(png, s)
    print("Bars and doubts…", flush=True)
    bars.main([png])
    print("Deciding doubtful bars…", flush=True)
    decide.main([png])
    print("OCR for chords and lyrics…", flush=True)
    subprocess.run([str(AI_PY), str(HERE / "ocr.py"), str(png)], check=False)
    info = full.build(png.stem)
    a.out.mkdir(parents=True, exist_ok=True)
    name = png.stem.rsplit("-", 1)[0]
    for ext in ("abc", "musicxml"):
        shutil.copy(full.OUT / f"{png.stem}.{ext}", a.out / f"{name}.{ext}")
    print(f"Wrote {a.out / name}.abc (for abcjs) and .musicxml")
    print(f"{info['notes']} notes; {info['review']} in bars still in doubt: check them by eye.")


if __name__ == "__main__":
    main()
