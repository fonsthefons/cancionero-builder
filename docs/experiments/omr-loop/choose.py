"""Free-VLM multiple choice for decide.py's "close" bars.

    /Users/fons/Documents/programs/pdf-worker/.venv/bin/python docs/experiments/omr-loop/choose.py [PAGE...]
    /Users/fons/Documents/programs/pdf-worker/.venv/bin/python docs/experiments/omr-loop/choose.py selftest

Needs pdf-worker's venv (ai_client, PIL); decide.py's JSON is read, decide.py is not imported (it needs verovio).
Per close voice: one image = the bar crop (3x) above its 2-3 rendered candidates (best render score first) labelled
A/B/C, in an order shuffled per model (position bias). Each model answers "A, B or C"; a candidate with >= 2 votes and
more than any other wins, else the bar stays flagged. Answers are cached in scratch/omr/choices/<model>/<page>_b<bar>_v<voice>.txt
(a failed call, e.g. 429, is not saved and is retried next run). Writes scratch/omr/choices/<page>.json, and each winner as "decided" in scratch/omr/decide/<page>.json (full.py reads it).
"""
import base64
import io
import json
import random
import re
import signal
import sys
import time
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from bars import carry, pair_idx  # noqa: E402
from score import load  # noqa: E402
from vote import PAGES, WORK, tokens  # noqa: E402

DECIDE = WORK.parent / "decide"
OUT = WORK.parent / "choices"
MODELS = [
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "particle-ai/particle-1:free",
    "google/gemma-4-31b-it:free",  # skipped for the bar when it fails (429)
]
PROMPT = ("The top image is one bar of a printed score (a scan). Below it are candidate engravings of that bar, "
          "labelled {labels}. Which candidate matches the top image: the same notes, pitches and rhythm? "
          "Answer {labels_or}.")
MARGIN_PX = 90
DOWN = set()  # models that failed in this run


# Not toolbox.text.normalize.slug: takes the name part of a model id ("vendor/name:free"), not text.
def slug(model: str) -> str:
    return model.split("/")[1].replace(":free", "")


def composite(crop: Image.Image, renders: list[Image.Image]) -> Image.Image:
    """The crop at 3x, then each render stretched to its width, with a letter in the left margin."""
    crop = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
    w = crop.width
    renders = [r.resize((w, max(1, round(r.height * w / r.width)))) for r in renders]
    sheet = Image.new("L", (w + MARGIN_PX, crop.height + sum(r.height + 40 for r in renders) + 40), 255)
    sheet.paste(crop, (MARGIN_PX, 0))
    draw, y = ImageDraw.Draw(sheet), crop.height + 40
    font = ImageFont.load_default(size=60)
    for i, r in enumerate(renders):
        draw.line([(0, y - 20), (sheet.width, y - 20)], fill=0, width=3)
        draw.text((10, y + r.height // 2 - 30), "ABC"[i], fill=0, font=font)
        sheet.paste(r, (MARGIN_PX, y))
        y += r.height + 40
    return sheet


def parse_answer(answer: str, n: int) -> int | None:
    """Index of the last standalone letter A.. in the answer (reasoning models explain first)."""
    letters = re.findall(r"(?<![A-Za-z])([A-C])(?![A-Za-z])", answer or "")
    letters = [x for x in letters if "ABC".index(x) < n]
    return "ABC".index(letters[-1]) if letters else None


def majority(picks: list[int | None]) -> int | None:
    top = Counter(p for p in picks if p is not None).most_common(2)
    return top[0][0] if top and top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]) else None


def voices_of(data: dict) -> list[dict]:
    out = {}
    for bar in data["bars"]:
        for v in bar["voices"]:
            o = out.setdefault(v["voice"], {"p": [], "d": [], "m": []})
            for p, d in v["notes"]:
                o["p"].append(p), o["d"].append(d), o["m"].append(bar["bar"])
    return [out[k] for k in sorted(out)]


def ref_bars(data: dict, ref: dict) -> dict:
    """(bar, voice) -> the reference notes there (same as decide.ref_bars)."""
    voted, out = voices_of(data), {}
    for ri, vi in enumerate(pair_idx(ref, {"voices": voted})):
        if vi is not None:
            rt = tokens(ref["voices"][ri])
            for t, b in zip(rt, carry(tokens(voted[vi]), rt, voted[vi]["m"])):
                out.setdefault((b, vi), []).append(list(t))
    return out


def ask(client, model: str, stem: str, bar: int, voice: int, crop, renders: list[Image.Image], order: list[int]):
    """The model's pick as an index into `renders` (None: no usable answer), cached."""
    target = OUT / slug(model) / f"{stem}_b{bar:02d}_v{voice}.txt"
    if target.exists():
        answer = target.read_text()
    else:
        buf = io.BytesIO()
        composite(crop, [renders[i] for i in order]).save(buf, "PNG")
        labels = ["A", "B", "C"][:len(order)]
        text = PROMPT.format(labels=", ".join(labels), labels_or=", ".join(labels[:-1]) + " or " + labels[-1])
        content = [{"type": "text", "text": text},
                   {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()}}]
        signal.alarm(240)  # a call once hung for 10+ min after a 429 despite timeout=180: hard wall-clock limit
        try:
            answer = client.chat(messages=[{"role": "user", "content": content}], model=model, fallbacks=False,
                                 timeout=180, retries=1, max_tokens=3000)
            signal.alarm(0)
        except Exception as error:
            signal.alarm(0)  # a failed call is no vote: logged, not saved, retried next run
            print(f"FAIL {slug(model)} {stem} b{bar} v{voice}: {str(error)[:150]}", flush=True)
            DOWN.add(model)  # a 429 here lasts minutes and each retry costs ~1 min: skip the model for this run
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(answer)
        print(f"ok {slug(model)} {stem} b{bar} v{voice}", flush=True)
        time.sleep(4)  # free tier: 20 requests/min
    k = parse_answer(answer, len(order))
    return None if k is None else order[k]


def main(pages: list[str]):
    from ai_client import get_client

    def on_alarm(*_):
        raise TimeoutError("no answer within 240 s")

    signal.signal(signal.SIGALRM, on_alarm)
    client = get_client("openrouter")
    OUT.mkdir(parents=True, exist_ok=True)
    total = Counter()
    per_model = {slug(m): Counter() for m in MODELS}
    for stem in pages:
        data = json.loads((DECIDE / f"{stem}.json").read_text())
        page = Image.open(PAGES / f"{stem}.png").convert("L")
        refp = PAGES / f"{stem}.ref.abc"
        truth = ref_bars(data, load(refp)) if refp.exists() else {}
        result = []
        for bar in data["bars"]:
            for v in bar["voices"]:
                if v.get("how") != "close" or bar["boxes"] is None:
                    continue
                cands = sorted((c for c in v["candidates"] if c.get("png") and c.get("score") is not None),
                               key=lambda c: -c["score"])[:3]
                if len(cands) < 2:
                    continue
                crop = page.crop(tuple(bar["boxes"][0]))
                renders = [Image.open(c["png"]).convert("L") for c in cands]
                want = truth.get((bar["bar"], v["voice"]))
                right = next((i for i, c in enumerate(cands) if c["notes"] == want), None)
                picks = {}
                for m in MODELS:
                    if m in DOWN and not (OUT / slug(m) / f"{stem}_b{bar['bar']:02d}_v{v['voice']}.txt").exists():
                        picks[slug(m)] = None
                        continue
                    order = list(range(len(cands)))
                    random.Random(f"{stem}{bar['bar']}{v['voice']}{m}").shuffle(order)
                    picks[slug(m)] = ask(client, m, stem, bar["bar"], v["voice"], crop, renders, order)
                    per_model[slug(m)]["asked"] += picks[slug(m)] is not None
                    per_model[slug(m)]["right"] += right is not None and picks[slug(m)] == right
                win = majority(list(picks.values()))
                total["close"] += 1
                total["truth among candidates"] += right is not None
                total["decided"] += win is not None
                total["right"] += win is not None and win == right
                total["wrong"] += win is not None and win != right
                if win is not None:  # kept as "close" so a rerun asks the same bars again (answers are cached)
                    v["decided"] = cands[win]["notes"]
                result.append({"bar": bar["bar"], "voice": v["voice"], "picks": picks, "winner": win, "right": right})
        (OUT / f"{stem}.json").write_text(json.dumps(result, indent=1))
        (DECIDE / f"{stem}.json").write_text(json.dumps(data, indent=1))  # full.py reads the decided notes from here
        print(f"{stem}: close {len(result)}, decided {sum(r['winner'] is not None for r in result)}, right "
              f"{sum(r['winner'] is not None and r['winner'] == r['right'] for r in result)}", flush=True)
    print(f"total: close calls {total['close']} (truth among candidates {total['truth among candidates']}), "
          f"decided {total['decided']}, right {total['right']}, wrong {total['wrong']}")
    for m, c in per_model.items():
        print(f"  {m}: answered {c['asked']}, right {c['right']}")
    if total["decided"]:
        share = total["right"] / total["decided"]
        print(f"decided calls right: {share:.0%} -> " + ("use the votes" if share >= 2 / 3 else
              "BELOW 2/3 right: leave all close calls flagged in S9"))


def selftest():
    assert parse_answer("Candidate B looks right.\n**B**", 3) == 1
    assert parse_answer("A", 2) == 0 and parse_answer("C", 2) is None and parse_answer("", 3) is None
    assert majority([0, 0, 1]) == 0 and majority([0, 1, 2]) is None and majority([0, 0, 1, 1]) is None
    assert majority([1, None, None, 1]) == 1 and majority([None, 2]) is None
    sheet = composite(Image.new("L", (100, 50), 255), [Image.new("L", (40, 20), 0), Image.new("L", (30, 30), 0)])
    assert sheet.size == (300 + MARGIN_PX, 150 + (150 + 40) + (300 + 40) + 40), sheet.size
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    else:
        main(sys.argv[1:] or sorted(p.stem for p in DECIDE.glob("*.json")))
