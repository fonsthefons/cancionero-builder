"""Note-by-note majority vote over several OMR readings of a page, scored against the reference.

    .venv-omr/bin/python docs/experiments/omr-loop/vote.py [PAGE.png...]

Readings: homr on the page scaled 0.8/0.9/1.0/1.1/1.25 (copies in scratch/omr/vote/) and Audiveris
(audiveris.py's output, run that first). Both engines are deterministic, so rescaling is what makes the
readings differ. Voting (ROVER-style): the reading that agrees most with the others is the pivot; every
other reading is aligned to it voice by voice (edit distance on (pitch, duration)); each pivot note takes the
majority token (a gap vote deletes it); a note other readings insert is kept when most readings insert it.
Also reports how the voted notes' errors split between notes all readings agreed on and the rest.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from audiveris import merged  # noqa: E402
from score import load, mean_pitch, score, similarity  # noqa: E402

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
PAGES = REPO / "scratch/omr/pages"
WORK = REPO / "scratch/omr/vote"
HOMR = [str(REPO / ".venv-omr/bin/python"), "-m", "homr.main"]  # not bin/homr: its #! line breaks if the venv moves
SCALES = (0.8, 0.9, 1.0, 1.1, 1.25)


def homr(page: Path, scale: float) -> Path:
    copy = WORK / f"{page.stem}_s{round(scale * 100):03d}.png"
    out = copy.with_suffix(".musicxml")
    if not out.exists():
        img = Image.open(page)
        if scale != 1.0:
            img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
        img.save(copy)
        subprocess.run([*HOMR, "--no-title", str(copy)], check=True, capture_output=True)
    return out


def align(a: list, b: list) -> list[tuple]:
    """Edit-distance alignment: (i, j) pairs, None on the side with a gap."""
    n, m = len(a), len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        dp[i][0] = i
    for j in range(m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
    out, i, j = [], n, m
    while i or j:
        if i and j and dp[i][j] == dp[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and dp[i][j] == dp[i - 1][j] + 1:
            out.append((i - 1, None))
            i -= 1
        else:
            out.append((None, j - 1))
            j -= 1
    return out[::-1]


def tokens(v: dict) -> list:
    return list(zip(v["p"], v["d"]))


def pair(pivot: dict, other: dict) -> list:
    """For each pivot voice, the other reading's voice nearest in mean pitch (or None)."""
    free = list(range(len(other["voices"])))
    out = []
    for pv in pivot["voices"]:
        j = min(free, key=lambda i: abs(mean_pitch(other["voices"][i]) - mean_pitch(pv)), default=None)
        if j is not None:
            free.remove(j)
        out.append(None if j is None else tokens(other["voices"][j]))
    return out


def vote_voice(piv: list, others: list) -> list[tuple]:
    """(token, agreed) per voted note."""
    total = 1 + len(others)
    slots = [[t] for t in piv]
    ins = [[] for _ in range(len(piv) + 1)]  # per gap: one list of inserted tokens per reading
    for o in others:
        if o is None:
            for s in slots:
                s.append(None)
            continue
        gaps = [[] for _ in range(len(piv) + 1)]
        nxt = 0
        for i, j in align(piv, o):
            if i is None:
                gaps[nxt].append(o[j])
            else:
                slots[i].append(None if j is None else o[j])
                nxt = i + 1
        for g, add in zip(ins, gaps):
            g.append(add)
    out = []
    for k in range(len(piv) + 1):
        seen = Counter(t for add in ins[k] for t in set(add))
        order = [t for add in ins[k] for t in add]
        out += [(t, False) for t in dict.fromkeys(order) if seen[t] > total / 2]
        if k < len(piv):
            win, n = Counter(slots[k]).most_common(1)[0]  # ties: the pivot's token (counted first)
            if win is not None:
                out.append((win, n == total))
    return out


def vote(readings: list[dict]) -> tuple[dict, list]:
    flat = [[t for v in r["voices"] for t in tokens(v)] for r in readings]
    pi = max(range(len(readings)), key=lambda i: sum(similarity(flat[i], f) for f in flat))
    pivot = readings[pi]
    paired = [pair(pivot, r) for k, r in enumerate(readings) if k != pi]
    voices, flags = [], []
    for vi, pv in enumerate(pivot["voices"]):
        res = vote_voice(tokens(pv), [p[vi] for p in paired])
        voices.append({"p": [t[0] for t, _ in res], "d": [t[1] for t, _ in res]})
        flags.append([a for _, a in res])
    return {**pivot, "voices": voices}, flags


def error_split(ref: dict, voted: dict, flags: list) -> tuple[int, int, int, int, int]:
    """Agreed notes, wrong agreed notes, split notes, wrong split notes, reference notes missing."""
    ag = ag_bad = sp = sp_bad = missing = 0
    free = list(range(len(voted["voices"])))
    for rv in ref["voices"]:
        j = min(free, key=lambda i: abs(mean_pitch(voted["voices"][i]) - mean_pitch(rv)), default=None)
        if j is None:
            missing += len(rv["p"])
            continue
        free.remove(j)
        r, c = tokens(rv), tokens(voted["voices"][j])
        for a, b in align(r, c):
            if b is None:
                missing += 1
                continue
            bad = a is None or r[a] != c[b]
            if flags[j][b]:
                ag, ag_bad = ag + 1, ag_bad + bad
            else:
                sp, sp_bad = sp + 1, sp_bad + bad
    return ag, ag_bad, sp, sp_bad, missing


def pd(r: dict) -> str:
    return f"{r['pitch']:.0%} / {r['duration']:.0%}"


def main(pages: list[Path]):
    WORK.mkdir(parents=True, exist_ok=True)
    print("| page | homr 1.0x | Audiveris | best single | vote homr ×5 | vote homr ×5 + Audiveris | agreed notes wrong | split notes wrong | missing |")
    print("|---|---|---|---|---|---|---|---|---|")
    for page in pages:
        ref = PAGES / f"{page.stem}.ref.abc"
        h = [load(homr(page, s)) for s in SCALES]
        aud = merged(page.stem)
        a = load(aud) if aud else None
        singles = [score(ref, x) for x in h + ([a] if a else [])]
        best = max(singles, key=lambda r: r["pitch"] + r["duration"])
        v_h, _ = vote(h)
        v_all, flags = vote(h + ([a] if a else []))
        ag, ag_bad, sp, sp_bad, miss = error_split(load(ref), v_all, flags)
        print(f"| {page.stem} | {pd(singles[SCALES.index(1.0)])} | {pd(singles[-1]) if a else '-'} | {pd(best)} "
              f"| {pd(score(ref, v_h))} | {pd(score(ref, v_all))} | {ag_bad}/{ag} | {sp_bad}/{sp} | {miss} |", flush=True)


def selftest():
    A, B, C, D = (60, 1), (62, 1), (64, 1), (65, 1)
    assert align([A, B], [A, C, B]) == [(0, 0), (None, 1), (1, 2)]
    # two readings drop B, one inserts D: the majority keeps B, drops D
    assert vote_voice([A, B, C], [[A, C], [A, B, C], [A, B, D, C], [A, B, C]]) == [(A, True), (B, False), (C, True)]
    # a note three of five readings add is inserted
    assert [t for t, _ in vote_voice([A, C], [[A, B, C], [A, B, C], [A, B, C], [A, C]])] == [A, B, C]
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        main([Path(p) for p in sys.argv[1:]] or sorted(PAGES.glob("*.png")))
