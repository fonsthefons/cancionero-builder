"""OCR a page's text lines (for chords and lyrics Audiveris misses) into scratch/omr/ocr/<page>.json.

    /Users/fons/Documents/programs/pdf-worker/.venv/bin/python docs/experiments/omr-loop/ocr.py [PAGE.png...]
    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/ocr.py [PAGE.png...]   # rapidocr fallback

Apple Vision (ai-client) where ocrmac is installed, else rapidocr. Each line: {"text", "conf", "box": [x0, y0, x1, y1]}
in page pixels. Pages already done are skipped (delete the JSON to redo one). Standard library + PIL.
"""
import json
import sys
from pathlib import Path

from PIL import Image

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
PAGES = REPO / "scratch/omr/pages"
OCR = REPO / "scratch/omr/ocr"


def apple(img: Image.Image) -> list[dict] | None:
    try:
        from ai_client import apple_vision
    except ImportError:
        return None
    if not apple_vision.available():
        return None
    w, h = img.size
    return [{"text": t, "conf": round(float(c), 3),
             "box": [round(x * w), round((1 - y - bh) * h), round((x + bw) * w), round((1 - y) * h)]}
            for t, c, (x, y, bw, bh) in apple_vision.recognize(img, ["es-ES", "it-IT"])]


def rapid(path: Path) -> list[dict]:
    from rapidocr import RapidOCR

    r = RapidOCR()(str(path))
    return [{"text": t, "conf": round(float(s), 3),
             "box": [round(min(p[0] for p in b)), round(min(p[1] for p in b)), round(max(p[0] for p in b)), round(max(p[1] for p in b))]}
            for b, t, s in zip(r.boxes if r.boxes is not None else [], r.txts or [], r.scores or [])]


def main(pages: list[Path]):
    OCR.mkdir(parents=True, exist_ok=True)
    for page in pages:
        out = OCR / f"{page.stem}.json"
        if out.exists():
            continue
        lines = apple(Image.open(page).convert("RGB"))
        engine = "apple_vision"
        if lines is None:
            lines, engine = rapid(page), "rapidocr"
        out.write_text(json.dumps({"engine": engine, "lines": lines}, ensure_ascii=False, indent=1))
        print(f"{page.stem}: {len(lines)} lines ({engine})", flush=True)


if __name__ == "__main__":
    main([Path(p) for p in sys.argv[1:]] or sorted(p for p in PAGES.glob("*.png") if p.with_suffix(".ref.abc").exists()))
