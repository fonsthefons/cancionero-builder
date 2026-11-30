"""Same free OpenRouter models on two PRINTED full pages (no pitch guides), scored against
Claude's transcription in scratch/omr/printed/ref_*.abc.

    pdf-worker/.venv/bin/python printed.py run     # resumes; skips saved answers
    pdf-worker/.venv/bin/python printed.py score
"""
import base64
import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run import answer_abc, parse, similarity, slug  # noqa: E402

DIR = Path("/Users/fons/Documents/programs/cancionero-builder/scratch/omr/printed")
MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "particle-ai/particle-1:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
]
PAGES = {  # name: source file
    "veni_veni": "veni-veni-emmanuel-traditional-latin-chant.pdf",
    "bendigamos": "bendigamos a cristo gilberto ley peña.webp",
}
PROMPT = """This image is a printed lead sheet: one melody line in treble clef, with chord names above and lyrics below.
Transcribe the whole melody, all systems in order, into ABC notation, with these rules:
- First line: the key from the key signature, e.g. K:G (1 sharp), K:D (2 sharps), K:F (1 flat), K:C (none).
- Then the notes. Unit length L:1/4: quarter note = no number, half = 2, dotted half = 3, whole = 4,
  eighth = /, sixteenth = //, dotted quarter = 3/2, dotted eighth = 3/4. Rests: z with the same lengths.
- Octaves: C4 (middle C) = C, B3 = B, A3 = A, , C5 = c, D5 = d.
- Bar lines | and repeat signs |: :| as printed; write repeated sections only once, as printed.
  Write accidentals (^ sharp, _ flat, = natural) only where printed next to a note.
- No chord names, no lyrics, no other headers.
Reply with only the ABC in a ```abc code block."""


def png(name: str) -> bytes:
    source = DIR / PAGES[name]
    if source.suffix == ".pdf":
        import fitz

        with fitz.open(source) as doc:
            return doc[0].get_pixmap(dpi=150).tobytes("png")
    from PIL import Image

    out = io.BytesIO()
    Image.open(source).convert("RGB").save(out, "PNG")
    return out.getvalue()


def run():
    from ai_client import get_client

    client = get_client("openrouter")
    images = {name: "data:image/png;base64," + base64.b64encode(png(name)).decode() for name in PAGES}
    for model in MODELS:
        folder = DIR / "answers" / slug(model)
        folder.mkdir(parents=True, exist_ok=True)
        for name in PAGES:
            target = folder / f"{name}.txt"
            if target.exists():
                continue
            messages = [{"role": "user", "content": [{"type": "text", "text": PROMPT},
                                                     {"type": "image_url", "image_url": {"url": images[name]}}]}]
            started = time.monotonic()
            try:
                answer = client.chat(messages=messages, model=model, fallbacks=False, timeout=240, retries=1,
                                     max_tokens=4000)
            except Exception as error:  # logged, not saved, retried next run
                print(f"FAIL {slug(model)} {name}: {str(error)[:200]}", flush=True)
                time.sleep(4)
                continue
            target.write_text(answer)
            print(f"ok {slug(model)} {name} {time.monotonic() - started:.0f}s", flush=True)
            time.sleep(4)


def score():
    print("| model | song | notes (ref/got) | pitch | duration | key right |")
    print("|---|---|---|---|---|---|")
    for model in MODELS:
        for name in PAGES:
            path = DIR / "answers" / slug(model) / f"{name}.txt"
            if not path.exists():
                print(f"| {slug(model)} | {name} | – | – | – | – |")
                continue
            ref, got = parse((DIR / f"ref_{name}.abc").read_text()), parse(answer_abc(path.read_text()))
            print(f"| {slug(model)} | {name} | {len(ref['pitches'])}/{len(got['pitches'])} "
                  f"| {similarity(ref['pitches'], got['pitches']):.0%} "
                  f"| {similarity(ref['durations'], got['durations']):.0%} | {ref['fifths'] == got['fifths']} |")


if __name__ == "__main__":
    {"run": run, "score": score}[sys.argv[1]]()
