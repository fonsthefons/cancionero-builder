"""Score an OMR result against a hand-made reference (standard library only).

    python score.py REF.abc CANDIDATE.(mxl|musicxml|xml|abc)
    python score.py selftest

Reference: ABC (V: voices, "Am" chords, w: lyrics). Candidate: MusicXML or ABC. Repeats are not expanded.
score(ref_path, cand_path) -> dict for other scripts.
"""
import re
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path("/Users/fons/Documents/programs/cancionero-builder")
FIFTHS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4}
SHARP_ORDER, FLAT_ORDER = "FCGDAEB", "BEADGCF"
STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
NOTE = r"(\^\^|\^|__|_|=)?([A-Ga-gz])([,']*)(\d*)(/*)(\d*)"
TOKEN = re.compile(r"\[([^\]]*)\](\d*)(/*)(\d*)|" + NOTE)
KINDS = {"major": "", "minor": "m", "dominant": "7", "minor-seventh": "m7", "major-seventh": "maj7",
         "diminished": "dim", "augmented": "aug", "suspended-fourth": "sus4", "major-sixth": "6", "minor-sixth": "m6"}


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


SPANISH = {"Do": "C", "Re": "D", "Mi": "E", "Fa": "F", "Sol": "G", "La": "A", "Si": "B"}


def norm_chord(s: str) -> str:
    """Root + m + 7: 'Am', 'F#m', 'G7', 'C' (bass note, extensions and maj7 dropped). Spanish names
    ('Rem', 'Fa#m', 'Sol7') are mapped to letters first."""
    s = s.split("/")[0].strip()
    s = re.sub(r"^(Sol|Do|Re|Mi|Fa|La|Si)", lambda m: SPANISH[m.group(1)], s)
    m = re.match(r"([A-G][#b]?)(.*)", s)
    if not m:
        return ""
    rest = m.group(2)
    minor = rest.startswith("m") and not rest.startswith("maj")
    return m.group(1) + ("m" if minor else "") + ("7" if "7" in rest and "maj" not in rest else "")


# one printed chord symbol, letter or Spanish names ("Rem", "Fa#m", "La4-6", "Am/E")
CHORD = re.compile(r"(?:[A-G]|Do|Re|Mi|Fa|Sol|La|Si)[#b]?(?:maj7|m7|m6|m|7|6|9|dim|aug|sus[24]|4-6)?(?:/[A-G][#b]?)?$")


def harmony_name(el) -> str:
    """norm_chord of a MusicXML <harmony> element."""
    alt = {1: "#", -1: "b"}.get(int(float(el.findtext("root/root-alter") or 0)), "")
    return norm_chord(el.findtext("root/root-step", "") + alt + KINDS.get((el.findtext("kind") or "major").strip(), ""))


def norm_syllable(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", s).lower() if c.isalnum())


def abc_dur(num, slashes, den, mult=1.0) -> float:
    n = float(num) if num else 1.0
    if slashes:
        n /= float(den) if den else 2 ** len(slashes)
    return round(n * mult, 4)


def parse_abc(text: str) -> dict:
    voices, lyrics, chords = {"1": []}, {}, {}
    key = time = None
    mult, cur, prev_w = 1.0, "1", False
    signs = {}
    for line in text.splitlines():
        line = line.split("%")[0].strip()
        if not line:
            continue
        f = re.match(r"([A-Za-z]):(.*)$", line)
        if f:
            tag, val = f.group(1), f.group(2).strip()
            if tag == "K" and key is None:
                key = fifths(val)
                if key:
                    signs = {c: (1 if key > 0 else -1) for c in (SHARP_ORDER[:key] if key > 0 else FLAT_ORDER[:-key])}
            elif tag == "M":
                time = {"C": (4, 4), "C|": (2, 2)}.get(val) or tuple(int(x) for x in val.split("/"))
            elif tag == "L":
                a, b = val.split("/")
                mult = 4 * int(a) / int(b)
            elif tag == "V" and val:
                cur = val.split()[0]
                voices.setdefault(cur, [])
            elif tag == "w" and not prev_w:
                words = val.replace("-", " ").split()
                lyrics.setdefault(cur, []).extend(norm_syllable(w) for w in words if w not in "_*|")
            prev_w = tag == "w"
            continue
        prev_w = False
        chords.setdefault(cur, []).extend(c for c in re.findall(r'"([^"^_<>@][^"]*)"', line))  # "^text" etc. are annotations
        line = re.sub(r'"[^"]*"|![^!]*!|\[\d|\[[A-Za-z]:[^\]]*\]', " ", line)
        for bar in line.split("|"):
            acc = {}  # bar-local accidentals, per letter and octave

            def midi(a, letter, octs):
                base = 60 + STEP[letter.upper()] + (12 if letter.islower() else 0)
                base += 12 * octs.count("'") - 12 * octs.count(",")
                if a:
                    acc[letter, octs] = {"^": 1, "^^": 2, "_": -1, "__": -2, "=": 0}[a]
                return base + acc.get((letter, octs), signs.get(letter.upper(), 0))

            for m in TOKEN.finditer(bar):
                if m.group(1) is not None:  # [..] stacked notes
                    inner = [i.groups() for i in re.finditer(NOTE, m.group(1))]
                    if not inner:
                        continue
                    d = abc_dur(*inner[0][3:], mult) * abc_dur(*m.group(2, 3, 4))
                    voices[cur].append(([midi(a, ltr, o) for a, ltr, o, *_ in inner], d))
                else:
                    a, ltr, o, *dd = m.group(5, 6, 7, 8, 9, 10)
                    voices[cur].append(([0] if ltr == "z" else [midi(a, ltr, o)], abc_dur(*dd, mult)))
    return pack(voices, [s for v in lyrics.values() for s in v], [norm_chord(c) for v in chords.values() for c in v], key, time)


def pack(events: dict, lyr: list, chords: list, key, time) -> dict:
    """events: voice -> [(pitches, dur)]; flatten stacks low to high, one duration per note."""
    out = []
    for k in sorted(events):
        pd = [(p, d) for ps, d in events[k] for p in sorted(ps)]
        if pd:
            out.append({"p": [p for p, _ in pd], "d": [d for _, d in pd]})
    return {"voices": out, "lyrics": [s for s in lyr if s], "chords": [c for c in chords if c], "fifths": key, "time": time}


def parse_xml(path: Path) -> dict:
    if path.suffix == ".mxl":
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if not n.startswith("META-INF") and n.endswith((".xml", ".musicxml")))
            data = z.read(name)
    else:
        data = path.read_bytes()
    root = ET.fromstring(data)
    events, lyr, chords, key, time = {}, [], [], None, None
    for pi, part in enumerate(root.iter("part")):
        div = 1.0
        for meas in part.findall("measure"):
            for el in meas:
                if el.tag == "attributes":
                    div = float(el.findtext("divisions") or div)
                    if key is None and el.findtext("key/fifths") is not None:
                        key = int(el.findtext("key/fifths"))
                    if time is None and el.find("time") is not None:
                        time = (int(el.findtext("time/beats")), int(el.findtext("time/beat-type")))
                elif el.tag == "harmony":
                    chords.append(harmony_name(el))
                elif el.tag == "note":
                    if el.find("grace") is not None or not el.findtext("duration"):
                        continue
                    if el.find("rest") is not None:
                        pitch = 0
                    elif el.find("pitch") is not None:
                        p = el.find("pitch")
                        pitch = 12 * (int(p.findtext("octave")) + 1) + STEP[p.findtext("step")] + round(float(p.findtext("alter") or 0))
                    else:
                        continue
                    k = (pi, int(el.findtext("staff", "1")), int(el.findtext("voice", "1")))
                    ev = events.setdefault(k, [])
                    if el.find("chord") is not None and ev:
                        ev[-1][0].append(pitch)
                        continue
                    ev.append(([pitch], round(float(el.findtext("duration")) / div, 4)))
                    lyr += [(l.get("number", "1"), "".join(t.text or "" for t in l.findall("text"))) for l in el.findall("lyric")]
    nums = {n for n, _ in lyr}
    want = "1" if "1" in nums else min(nums, default="1")
    return pack(events, [norm_syllable(t) for n, t in lyr if n == want], chords, key, time)


def load(path) -> dict:
    if isinstance(path, dict):  # already loaded (vote.py passes voted readings)
        return path
    p = Path(path)
    return parse_abc(p.read_text()) if p.suffix == ".abc" else parse_xml(p)


def mean_pitch(v: dict) -> float:
    ps = [p for p in v["p"] if p]
    return sum(ps) / len(ps) if ps else 0.0


def score(ref_path, cand_path) -> dict:
    ref, cand = load(ref_path), load(cand_path)
    free = list(range(len(cand["voices"])))
    rows = []
    for rv in ref["voices"]:  # greedy pairing on mean pitch
        j = min(free, key=lambda i: abs(mean_pitch(cand["voices"][i]) - mean_pitch(rv)), default=None)
        if j is None:
            rows.append({"n_ref": len(rv["p"]), "n_cand": 0, "pitch": 0.0, "duration": 0.0})
            continue
        free.remove(j)
        cv = cand["voices"][j]
        rows.append({"n_ref": len(rv["p"]), "n_cand": len(cv["p"]),
                     "pitch": similarity(rv["p"], cv["p"]), "duration": similarity(rv["d"], cv["d"])})
    rows += [{"n_ref": 0, "n_cand": len(cand["voices"][i]["p"]), "pitch": 0.0, "duration": 0.0} for i in free]
    weights = [max(r["n_ref"], r["n_cand"]) if not r["n_ref"] else r["n_ref"] for r in rows]
    total = sum(weights) or 1
    return {
        "name": Path(ref_path).name.split(".")[0],
        "voices": rows,
        "notes_ref": sum(r["n_ref"] for r in rows),
        "notes_cand": sum(r["n_cand"] for r in rows),
        "pitch": sum(w * r["pitch"] for w, r in zip(weights, rows)) / total,
        "duration": sum(w * r["duration"] for w, r in zip(weights, rows)) / total,
        "key": int((ref["fifths"] or 0) == (cand["fifths"] or 0)),  # no key signature = C
        "time": "na" if ref["time"] is None else int(ref["time"] == cand["time"]),
        "lyrics": similarity(ref["lyrics"], cand["lyrics"]) if ref["lyrics"] else "na",
        "chords": similarity(ref["chords"], cand["chords"]) if ref["chords"] else "na",
    }


def fmt(x) -> str:
    return x if isinstance(x, str) else f"{x:.2f}"


def report(r: dict) -> str:
    lines = [f"voice {i + 1}: notes {v['n_ref']}/{v['n_cand']} pitch={v['pitch']:.2f} duration={v['duration']:.2f}"
             for i, v in enumerate(r["voices"])]
    lines.append(f"TOTAL page={r['name']} notes={r['notes_ref']}/{r['notes_cand']} pitch={r['pitch']:.2f} "
                 f"duration={r['duration']:.2f} key={r['key']} time={r['time']} lyrics={fmt(r['lyrics'])} chords={fmt(r['chords'])}")
    return "\n".join(lines)


SELF_ABC = """X:1
T:selftest
M:4/4
L:1/4
K:G
V:1
"G"G A [GB]2 | "D7"d c B2 |]
w: Hel-lo wor-ld a-gain
V:2
D,2 G,2 | A,4 |]
"""


def _xml_note(step, octave, dur, voice, lyric="", chord=False):
    ly = f"<lyric number='1'><text>{lyric}</text></lyric>" if lyric else ""
    return (f"<note>{'<chord/>' if chord else ''}<pitch><step>{step}</step><octave>{octave}</octave></pitch>"
            f"<duration>{dur}</duration><voice>{voice}</voice>{ly}</note>")


def selftest() -> None:
    d = REPO / "scratch/omr/selftest"
    d.mkdir(parents=True, exist_ok=True)
    ref, changed, xml = d / "self.ref.abc", d / "self_changed.abc", d / "self.musicxml"
    ref.write_text(SELF_ABC)
    changed.write_text(SELF_ABC.replace("G A [GB]2", "G B [GB]2"))
    n = _xml_note
    m1 = ("<attributes><divisions>1</divisions><key><fifths>1</fifths></key><time><beats>4</beats>"
          "<beat-type>4</beat-type></time></attributes><harmony><root><root-step>G</root-step></root><kind>major</kind></harmony>"
          + n("G", 4, 1, 1, "Hel") + n("A", 4, 1, 1, "lo") + n("G", 4, 2, 1, "wor") + n("B", 4, 2, 1, chord=True)
          + "<backup><duration>4</duration></backup>" + n("D", 3, 2, 2) + n("G", 3, 2, 2))
    m2 = ("<harmony><root><root-step>D</root-step></root><kind>dominant</kind></harmony>"
          + n("D", 5, 1, 1, "ld") + n("C", 5, 1, 1, "a") + n("B", 4, 2, 1, "gain")
          + "<backup><duration>4</duration></backup>" + n("A", 3, 4, 2))
    xml.write_text(f"<score-partwise><part-list/><part id='P1'><measure number='1'>{m1}</measure>"
                   f"<measure number='2'>{m2}</measure></part></score-partwise>")
    same = score(ref, ref)
    assert (same["pitch"], same["duration"], same["key"], same["time"], same["lyrics"], same["chords"]) == (1, 1, 1, 1, 1, 1), report(same)
    assert [norm_chord(c) for c in ("Rem", "Fa#m", "Sol7", "La4-6", "Do", "Sib", "Am/E")] == ["Dm", "F#m", "G7", "A", "C", "Bb", "Am"]
    assert all(CHORD.match(c) for c in ("Rem", "Fa#m", "La4-6", "Am/E", "Bb7")) and not any(CHORD.match(c) for c in ("Rex", "ma", "Em-"))
    assert same["notes_ref"] == 10 and len(load(ref)["lyrics"]) == 6 and load(ref)["chords"] == ["G", "D7"]
    x = score(ref, xml)
    assert (x["pitch"], x["duration"], x["key"], x["time"], x["lyrics"], x["chords"]) == (1, 1, 1, 1, 1, 1), report(x)
    c = score(ref, changed)
    assert c["pitch"] < 1 and c["duration"] == 1, report(c)
    print(report(c))
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        selftest()
    elif len(sys.argv) == 3:
        print(report(score(sys.argv[1], sys.argv[2])))
    else:
        sys.exit(__doc__)
