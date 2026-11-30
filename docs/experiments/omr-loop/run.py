"""The whole omr-loop on the test pages, then the numbers for README.md.

    scratch/omr/homr-venv/bin/python docs/experiments/omr-loop/run.py [PAGE...]   # default: the 6 test pages

Once: textlayer.py (PDF sources). Per page, in order: audiveris.py, homr.py, vote.py, bars.py, decide.py, ocr.py,
choose.py (AI calls), full.py. Each step skips what it already made, so a rerun costs little. Prints a markdown table: pitch / duration /
lyrics / chords for homr alone, Audiveris alone and after the loop; notes left for review; bars decided by rule,
render and VLM; AI answers; seconds per page; and the gate verdict (>= 90% pitches on every page, < 10% notes for review).
Standard library only (ocr, textlayer and choose run in pdf-worker's venv, which has ai_client and PyMuPDF).
"""
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audiveris import merged  # noqa: E402
from score import score  # noqa: E402

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
HERE = REPO / "docs/experiments/omr-loop"
PAGES = REPO / "scratch/omr/pages"
OMR = REPO / "scratch/omr"
HOMR_PY = OMR / "homr-venv/bin/python"
AI_PY = Path("/Users/fons/Documents/programs/pdf-worker/.venv/bin/python")
TEST_PAGES = ["veni_veni", "bendigamos", "organo_281_este_es_el_dia", "organo_153_resucito",
              "organo_152_pascua", "organo_151_quedate"]
# (script, interpreter, argument: "png" = page image, "stem" = page name)
STEPS = [
    ("audiveris.py", HOMR_PY, "png"),
    ("homr.py", HOMR_PY, "png"),
    ("vote.py", HOMR_PY, "png"),
    ("bars.py", HOMR_PY, "png"),
    ("decide.py", HOMR_PY, "png"),
    ("ocr.py", AI_PY, "png"),
    ("choose.py", AI_PY, "stem"),
    ("full.py", HOMR_PY, "png"),
]
KEYS = ("pitch", "duration", "lyrics", "chords")


def fmt(value) -> str:
    return "–" if value is None else f"{value:.0%}"


def run_page(stem: str) -> float:
    """All steps for one page; seconds taken. Stops at the first failing step."""
    started = time.monotonic()
    for script, python, arg in STEPS:
        target = stem if arg == "stem" else str(PAGES / f"{stem}.png")
        print(f"[{stem}] {script}", flush=True)
        subprocess.run([str(python), str(HERE / script), target], check=True)
    return time.monotonic() - started


def stats(ref: Path, cand: Path | None) -> dict | None:
    if cand is None or not cand.exists():
        return None
    r = score(ref, cand)
    return {k: r[k] for k in KEYS}


def loop_counts(stem: str) -> dict:
    """Notes left for review and bars decided by rule / render / VLM, from decide.py's JSON and choose.py's winners."""
    data = json.loads((OMR / "decide" / f"{stem}.json").read_text())
    choices = OMR / "choices" / f"{stem}.json"
    won = {(r["bar"], r["voice"]) for r in json.loads(choices.read_text()) if r["winner"] is not None} if choices.exists() else set()
    how, left, notes = Counter(), 0, 0
    for bar in data["bars"]:
        for v in bar["voices"]:
            notes += len(v["notes"])
            h = v.get("how")
            if h not in ("rule", "render", "close"):
                continue
            if h == "close" and (bar["bar"], v["voice"]) in won:
                h = "vlm"
            how[h] += 1
            if h == "close":
                left += len(v["notes"])
    ai = sum(1 for _ in (OMR / "choices").glob(f"*/{stem}_b*_v*.txt"))
    return {"left": left / notes if notes else 0.0, "how": how, "ai": ai, "ocr": (OMR / "ocr" / f"{stem}.json").exists()}


def main(pages: list[str]):
    # textlayer.py with no arguments reads every page that has a PDF source (only those have a text layer)
    subprocess.run([str(AI_PY), str(HERE / "textlayer.py")], check=True)
    ref = {s: PAGES / f"{s}.ref.abc" for s in pages}
    rows, gate = [], True
    for stem in pages:
        seconds = run_page(stem)
        homr = stats(ref[stem], OMR / "homr" / f"{stem}.musicxml")
        aud_path = merged(stem)
        aud = stats(ref[stem], aud_path)
        loop = stats(ref[stem], OMR / "out" / f"{stem}.musicxml")
        c = loop_counts(stem)
        gate = gate and loop is not None and loop["pitch"] is not None and loop["pitch"] >= 0.9 and c["left"] < 0.1
        cell = lambda s: "–" if s is None else " / ".join(fmt(s[k]) for k in KEYS)  # noqa: E731
        rows.append(f"| {stem} | {cell(homr)} | {cell(aud)} | {cell(loop)} | {c['left']:.0%} "
                    f"| {c['how']['rule']} / {c['how']['render']} / {c['how']['vlm']} (left {c['how']['close']}) "
                    f"| {c['ai']} | {seconds:.0f} |")
    print("| page | homr: pitch / dur / lyrics / chords | Audiveris | after loop | notes for review "
          "| bars: rule / render / VLM | AI answers | s/page |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))
    print(f"Gate: {'met' if gate else 'NOT met'} (>= 90% pitches and < 10% notes for review on every page)")


if __name__ == "__main__":
    main(sys.argv[1:] or TEST_PAGES)
