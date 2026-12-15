import re
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from builder.book import load_book  # noqa: E402
from builder.songs import load_song  # noqa: E402
from importer import mscz  # noqa: E402

FIXTURE = ROOT / "tests/fixtures/maria.musicxml"
def chords(music):
    """The chord symbols in a voice ("^Fine" words are not chords)."""
    return [q for q in re.findall(r'"([^"]*)"', music) if not q.startswith("^")]


def bodies(abc):
    """{voice id: its music lines joined}."""
    out, voice = {}, None
    for line in abc.splitlines():
        m = re.match(r"\[V:(\w+)\]$", line)
        if m:
            voice = m.group(1)
        elif voice and not line.startswith("w:"):
            out[voice] = out.get(voice, "") + " " + line
    return out


def test_convert_voices_and_chords():
    abc = mscz.convert(FIXTURE)
    heads = re.findall(r"^V:(\S+)", abc, re.M)
    assert heads == [f"v{n}" for n in range(1, 9)] + ["chords"]
    assert "V:chords\n" in abc  # no name
    assert "{(v1 v3 chords) | (v2 v4)}" in abc
    music = bodies(abc)
    assert chords(music["chords"])[:2] == ["Ab", "Bbm7"] and chords(music["v1"]) == []
    assert "^Fine" in music["v1"]


def test_every_voice_has_the_same_bars(monkeypatch):
    monkeypatch.setattr(mscz, "PLAIN_BARS", True)
    counts = {v: m.count("|") for v, m in bodies(mscz.convert(FIXTURE)).items()}
    assert len(counts) == 9 and len(set(counts.values())) == 1


def length(music):
    """Total length of an ABC voice in eighths; (p:q:r scales the next r notes by q/p."""
    music = re.sub(r'"[^"]*"|![^!]*!|\[K:[^\]]*\]', "", music)
    tot, scale, left = Fraction(0), Fraction(1), 0
    for m in re.finditer(r"\((\d+):(\d+):(\d+)|(\[[^\]]*\]|[_^=]*[A-Ga-gzx][,']*)(\d*)(/*)(\d*)", music):
        if m.group(1):
            scale, left = Fraction(int(m.group(2)), int(m.group(1))), int(m.group(3))
            continue
        den = int(m.group(7)) if m.group(7) else 2 ** len(m.group(6))
        tot += Fraction(int(m.group(5) or 1), den) * (scale if left else 1)
        left = max(left - 1, 0)
    return tot


def test_every_voice_has_the_same_length():
    lens = {v: length(m) for v, m in bodies(mscz.convert(FIXTURE)).items()}
    assert len(lens) == 9 and len(set(lens.values())) == 1, lens


TRIPLETS = """<score-partwise><part-list><score-part id="P1"><part-name>S</part-name></score-part></part-list>
<part id="P1"><measure number="1">
<attributes><divisions>6</divisions><key><fifths>0</fifths></key><time><beats>2</beats><beat-type>4</beat-type></time>
<clef><sign>G</sign><line>2</line></clef></attributes>
<harmony><root><root-step>C</root-step></root><kind>major</kind></harmony>
{n}<duration>2</duration>{tm}<notations><tuplet type="start"/></notations></note>
{n}<duration>2</duration>{tm}</note>
{n}<duration>2</duration>{tm}<notations><tuplet type="stop"/></notations></note>
{n}<duration>4</duration>{tm}<notations><tuplet type="start"/></notations></note>
{n}<duration>2</duration>{tm}<notations><tuplet type="stop"/></notations></note>
</measure><measure number="2">
{n}<duration>12</duration><tie type="start"/></note>
<note><chord/><pitch><step>E</step><octave>4</octave></pitch><duration>12</duration></note>
</measure></part></score-partwise>""".format(
    n="<note><pitch><step>C</step><octave>4</octave></pitch>",
    tm="<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>")


def test_back_to_back_tuplets_and_chord_ties(tmp_path):
    xml = tmp_path / "t.musicxml"
    xml.write_text(TRIPLETS, encoding="utf-8")
    music = bodies(mscz.convert(xml))
    assert "(3:2:3" in music["v1"] and "(3:2:2" in music["v1"]
    assert "[C-E]" in music["v1"]  # only the tied note of the chord is tied
    assert "(" not in music["chords"] and '"C"x2 x2' in music["chords"]
    assert length(music["v1"]) == length(music["chords"]) == 8


def test_split_len_odd_gap():
    pieces = mscz.split_len(Fraction(2, 3))  # a triplet eighth
    assert 0 < Fraction(2, 3) - sum(pieces) < Fraction(1, 16)


def test_lyrics():
    text = mscz.lyrics(mscz.convert(FIXTURE))
    # the score spells "Sion" without the accent
    assert text.startswith("¡Hija de Sion, alégrate")
    assert "*" not in text and "~" not in text and "-" not in text
    assert "\n\n1. Álzate y resplandece" in text


def test_add_scores(tmp_path, monkeypatch):
    root = tmp_path / "book"
    root.mkdir()
    (root / "book.yaml").write_text("title: T\n", encoding="utf-8")
    src = tmp_path / "maria.mscz"
    src.write_bytes(b"zip")
    monkeypatch.setattr(mscz, "mscz_to_abc", lambda _: mscz.convert(FIXTURE))
    book = load_book(root)
    [path] = mscz.add_scores(book, tmp_path, log=lambda _: None)
    song = load_song(path)
    assert (song.title, song.autor, song.key) == ("Hija de Sión", "L. Deiss", "Ab")
    assert song.score.startswith("X:1") and "V:chords" in song.score
    assert (root / "sources/maria.mscz").read_bytes() == b"zip"
    logged = []
    assert mscz.add_scores(book, src, log=logged.append) == [] and "skipped" in logged[0]
