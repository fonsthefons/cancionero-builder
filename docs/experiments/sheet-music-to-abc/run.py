"""Free OpenRouter vision models: staff crop with pitch guides -> ABC melody, scored against
the song's current `melody:`.

    pdf-worker/.venv/bin/python run.py run      # guides + model calls (resumes; skips saved answers)
    pdf-worker/.venv/bin/python run.py score    # table from the saved answers
    pdf-worker/.venv/bin/python run.py selftest

Run with pdf-worker's venv (it has ai_client); guides use cancionero's venv (PIL).
"""
import base64
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
LIT = REPO / "scratch/liturgia"
SONGS = REPO / "templates/liturgia/songs"
OUT = REPO / "scratch/omr"
MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "particle-ai/particle-1:free",
    "google/gemma-4-31b-it:free",
]
# (set, crop, song file): semitonos from tonos.pdf p. 54, himnos from himnos.pdf pp. 3-10.
SAMPLE = [
    ("semitono", "b1/s01.png", "semitonos_de_2-01-suplicante_1"),
    ("semitono", "b1/s03.png", "semitonos_de_2-03-alegre_1"),
    ("semitono", "b1/s05.png", "semitonos_de_2-05-narrativo_breve"),
    ("semitono", "b1/s07.png", "semitonos_de_2-07-suplicante_4"),
    ("semitono", "b1/s09.png", "semitonos_de_2-09-narrativo_largo"),
    ("semitono", "b1/s11.png", "semitonos_de_2-11-alegre_5"),
    ("himno", "h1/crops/p3_0.15_0.71_0.5_0.81.png", "himno_laudes-buenos_dias_senor"),
    ("himno", "h1/crops/p4_0.15_0.535_0.55_0.625.png", "himno_laudes-somos_el_pueblo_de_la_pascua"),
    # alfarero (p5) dropped: staff_guides.py finds only 2 staff lines in its crop.
    ("himno", "h1/crops/p6_0.15_0.705_0.5_0.81.png", "himno_laudes-cristo_alegria_del_mundo"),
    ("himno", "h1/crops/p8_0.17_0.6_0.5_0.7.png", "himno_laudes-al_filo_de_los_gallos"),
    ("himno", "h1/crops/p9_0.15_0.735_0.5_0.83.png", "himno_laudes-alegre_la_manana"),
    ("himno", "h1/crops/p10_0.17_0.53_0.5_0.63.png", "himno_laudes-crece_la_luz_bajo_tu_hermosa_mano"),
]
PROMPT = """This image is one handwritten staff of a song in treble clef (a guitar tab may be below it).
Coloured dotted lines with labels mark the pitch of every staff line and space (A3 ... G5).
Transcribe the melody of the staff into ABC notation, with these rules:
- First line: the key from the key signature, e.g. K:G (1 sharp), K:D (2 sharps), K:F (1 flat), K:C (none).
- Then the notes on one line. Unit length L:1/4: quarter note = no number, half = 2, whole or breve = 4,
  eighth = /, sixteenth = //, dotted quarter = 3/2, dotted eighth = 3/4.
- Octaves: C4 = C, B3 = B, (comma), A3 = A, , C5 = c, D5 = d.
- Bar lines | and double bars || as in the staff. Write accidentals (^ sharp, _ flat, = natural) only where printed
  next to a note; the key signature applies to the other notes.
- No chord names, no lyrics, no other headers.
Reply with only the ABC in a ```abc code block."""

FIFTHS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4}
SHARP_ORDER, FLAT_ORDER = "FCGDAEB", "BEADGCF"
STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
NOTE = re.compile(r"(\^\^|\^|__|_|=)?([A-Ga-gz])([,']*)(\d*)(/*)(\d*)")
JUNK = re.compile(r'"[^"]*"|![^!]*!|\[?[A-Za-z]:[^\]\n]*\]?|[|:\[\]()\-\s>.~]')


def fifths(key: str) -> int | None:
    """Sharps (+) or flats (-) of an ABC key such as G, Em, Bb, F#m."""
    m = re.match(r"([A-G][b#]?)(m(?:in)?)?$", key.strip().split()[0] if key.strip() else "")
    if not m:
        return None
    tonic, minor = m.group(1), m.group(2)
    if minor:
        minors = {"A": 0, "E": 1, "B": 2, "F#": 3, "C#": 4, "D": -1, "G": -2, "C": -3, "F": -4}
        return minors.get(tonic)
    return FIFTHS.get(tonic)


def parse(abc: str) -> dict:
    """{'fifths', 'pitches' (MIDI, rests 0), 'durations' (quarters), 'clean'} of an ABC body."""
    key, body = None, []
    for line in abc.strip().splitlines():
        line = line.strip()
        if line.startswith("K:"):
            key = fifths(line[2:])
        elif re.match(r"[A-Za-z]:", line) or line.startswith("```") or not line:
            continue
        else:
            body.append(line)
    text = " ".join(body)
    signs = {}
    if key:
        for letter in (SHARP_ORDER[:key] if key > 0 else FLAT_ORDER[:-key]):
            signs[letter] = 1 if key > 0 else -1
    pitches, durations = [], []
    for m in NOTE.finditer(JUNK.sub(" ", text)):
        acc, letter, octs, num, slashes, den = m.groups()
        n = float(num) if num else 1.0
        if slashes:
            n /= float(den) if den else 2 ** len(slashes)
        durations.append(n)
        if letter == "z":
            pitches.append(0)
            continue
        base = 60 + STEP[letter.upper()] + (12 if letter.islower() else 0)
        base += 12 * octs.count("'") - 12 * octs.count(",")
        # shortcut: bar-local accidentals don't carry to later notes; fine for these short staffs.
        shift = {"^": 1, "^^": 2, "_": -1, "__": -2, "=": 0}[acc] if acc else signs.get(letter.upper(), 0)
        pitches.append(base + shift)
    leftover = NOTE.sub("", JUNK.sub(" ", text)).replace("/", "").strip()
    return {"fifths": key, "pitches": pitches, "durations": durations, "clean": bool(pitches) and not leftover}


def similarity(a: list, b: list) -> float:
    """1 - Levenshtein(a, b) / max(len)."""
    if not a and not b:
        return 1.0
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return 1 - prev[-1] / max(len(a), len(b))


def reference(song: str) -> str:
    text = (SONGS / f"{song}.md").read_text()
    block = re.search(r"^melody: \|\n((?:  .*\n)+)", text, re.M).group(1)
    return "\n".join(line[2:] for line in block.splitlines())


def answer_abc(answer: str) -> str:
    m = re.search(r"```(?:abc)?\s*\n(.*?)```", answer, re.S)
    return m.group(1) if m else answer


# Not toolbox.text.normalize.slug: takes the name part of a model id ("vendor/name:free"), not text.
def slug(model: str) -> str:
    return model.split("/")[1].replace(":free", "")


def run():
    from ai_client import get_client

    client = get_client("openrouter")
    (OUT / "guided").mkdir(parents=True, exist_ok=True)
    for _, crop, song in SAMPLE:
        guided = OUT / "guided" / f"{song}.png"
        if not guided.exists():
            subprocess.run([str(REPO / ".venv/bin/python"), str(REPO / "scratch/staff_guides.py"),
                            str(LIT / crop), str(guided)], check=True)
    for model in MODELS:
        folder = OUT / "answers" / slug(model)
        folder.mkdir(parents=True, exist_ok=True)
        for _, _, song in SAMPLE:
            target = folder / f"{song}.txt"
            if target.exists():
                continue
            image = "data:image/png;base64," + base64.b64encode((OUT / "guided" / f"{song}.png").read_bytes()).decode()
            messages = [{"role": "user", "content": [{"type": "text", "text": PROMPT},
                                                     {"type": "image_url", "image_url": {"url": image}}]}]
            started = time.monotonic()
            try:
                answer = client.chat(messages=messages, model=model, fallbacks=False, timeout=180, retries=1,
                                     max_tokens=2000)  # a runaway answer once ran to 131k tokens
            except Exception as error:  # a failed call is a result too: logged, not saved, retried next run
                print(f"FAIL {slug(model)} {song}: {str(error)[:200]}", flush=True)
                time.sleep(4)
                continue
            target.write_text(answer)
            print(f"ok {slug(model)} {song} {time.monotonic() - started:.0f}s", flush=True)
            time.sleep(4)  # free tier: 20 requests/min


def score():
    print("| model | set | answered | pitch | duration | exact pitches | key right | parses |")
    print("|---|---|---|---|---|---|---|---|")
    for model in MODELS:
        for group in ("semitono", "himno", "all"):
            rows = [s for s in SAMPLE if group in ("all", s[0])]
            p = d = exact = keys = clean = n = 0
            for _, _, song in rows:
                path = OUT / "answers" / slug(model) / f"{song}.txt"
                if not path.exists():
                    continue
                ref, got = parse(reference(song)), parse(answer_abc(path.read_text()))
                n += 1
                p += similarity(ref["pitches"], got["pitches"])
                d += similarity(ref["durations"], got["durations"])
                exact += ref["pitches"] == got["pitches"]
                keys += ref["fifths"] == got["fifths"] or (not ref["fifths"] and not got["fifths"])
                clean += got["clean"]
            if n:
                print(f"| {slug(model)} | {group} | {n}/{len(rows)} | {p / n:.0%} | {d / n:.0%} "
                      f"| {exact}/{n} | {keys}/{n} | {clean}/{n} |")


def selftest():
    r = parse('K:G\n"G"D4 G "Em"E2 | "C"C4 E "D"D4 || "G"D4 "Em"B,')
    assert r["fifths"] == 1 and r["pitches"] == [62, 67, 64, 60, 64, 62, 62, 59], r
    assert r["durations"] == [4, 1, 2, 4, 1, 4, 4, 1] and r["clean"], r
    r = parse("K:D\nB,/ B,/ F/ F/ E/ F")
    assert r["pitches"] == [59, 59, 66, 66, 64, 66] and r["durations"][0] == 0.5, r
    assert parse("K:F\nA3/4A/4 B")["pitches"][-1] == 70
    assert fifths("Em") == 1 and fifths("Dm") == -1
    assert similarity([1, 2, 3], [1, 2, 4]) == 1 - 1 / 3
    for _, _, song in SAMPLE:
        assert parse(reference(song))["clean"], song
    print("selftest ok")


if __name__ == "__main__":
    {"run": run, "score": score, "selftest": selftest}[sys.argv[1]]()
