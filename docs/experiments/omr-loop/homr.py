"""homr on the test pages (copies in scratch/omr/homr/, since homr writes <page>.musicxml beside its input),
then score.py against each page's reference. Same table as audiveris.py.

    .venv/bin/python homr.py [PAGE.png ...]   # default: every scratch/omr/pages/*.png with a .ref.abc

homr runs from its own Python 3.12 venv (.venv-omr; `pip install "homr[cpu]"`).
Pages already converted are not run again.
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from audiveris import PAGES, fmt  # noqa: E402
from score import score  # noqa: E402

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
WORK = REPO / "scratch/omr/homr"
HOMR = [str(REPO / ".venv-omr/bin/python"), "-m", "homr.main"]  # not bin/homr: its #! line breaks if the venv moves


def convert(page: Path) -> float:
    target = WORK / f"{page.stem}.musicxml"
    if target.exists():
        return 0.0
    WORK.mkdir(parents=True, exist_ok=True)
    copy = WORK / page.name
    shutil.copy(page, copy)
    started = time.monotonic()
    subprocess.run([*HOMR, "--no-title", str(copy)], check=False)
    return time.monotonic() - started


def main(pages: list[Path]):
    rows = []
    for page in pages:
        seconds = convert(page)
        out = WORK / f"{page.stem}.musicxml"
        if not out.exists():
            rows.append(f"| {page.stem} | homr failed | | | | | | | {seconds:.0f} |")
            continue
        r = score(PAGES / f"{page.stem}.ref.abc", out)
        rows.append(f"| {page.stem} | {r['notes_ref']}/{r['notes_cand']} | {fmt(r['pitch'])} | {fmt(r['duration'])} "
                    f"| {fmt(r['key'])} | {fmt(r['time'])} | {fmt(r['lyrics'])} | {fmt(r['chords'])} | {seconds:.0f} |")
    print("| page | notes ref/got | pitch | duration | key | time | lyrics | chords | seconds |")
    print("|---|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))


if __name__ == "__main__":
    args = [Path(a) for a in sys.argv[1:]]
    main(args or sorted(p for p in PAGES.glob("*.png") if (PAGES / f"{p.stem}.ref.abc").exists()))
