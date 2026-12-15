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
    music = re.sub(r'"[^"]*"|![^!]*!|\[K:[^\]]*\]|\[\|\]', "", music)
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


def note(pitch, dur, extra=""):
    step, octave = pitch
    return f"<note><pitch><step>{step}</step><octave>{octave}</octave></pitch><duration>{dur}</duration>{extra}</note>"


def word(text, syllabic="single"):
    return f'<lyric number="1"><syllabic>{syllabic}</syllabic><text>{text}</text></lyric>'


BEAM = '<beam number="1">{}</beam>'
TRIP = "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>"
# 2/4, quarter = 6 ticks. Measure 1 (30 ticks, a chant line): "Al-" | beamed D E | triplet F G A | B half;
# the bass holds C3 for 18 ticks then 12. Measure 2 is an ordinary 2/4 bar.
CHANT = """<score-partwise><part-list><score-part id="P1"><part-name>S</part-name></score-part>
<score-part id="P2"><part-name>B</part-name></score-part></part-list>
<part id="P1"><measure number="1">
<attributes><divisions>6</divisions><key><fifths>0</fifths></key><time><beats>2</beats><beat-type>4</beat-type></time></attributes>
{c}{d}{e}{f}{g}{a}{b}</measure><measure number="2">{c2}{d2}</measure></part>
<part id="P2"><measure number="1">
<attributes><divisions>6</divisions><clef><sign>F</sign><line>4</line></clef></attributes>
{h1}{h2}</measure><measure number="2">{h3}</measure></part></score-partwise>""".format(
    c=note("C4", 6, word("Al", "begin")),
    d=note("D4", 3, BEAM.format("begin") + word("za", "end")),
    e=note("E4", 3, BEAM.format("end") + word("te")),
    f=note("F4", 2, TRIP + BEAM.format("begin") + '<notations><tuplet type="start"/></notations>' + word("luz")),
    g=note("G4", 2, TRIP + BEAM.format("continue") + word("y")),
    a=note("A4", 2, TRIP + BEAM.format("end") + '<notations><tuplet type="stop"/></notations>' + word("paz")),
    b=note("B4", 12, word("fin")), c2=note("C4", 6), d2=note("D4", 6),
    h1=note("C3", 18), h2=note("C3", 12), h3=note("C3", 12))


def bar_times(music):
    """Where each invisible bar falls, in eighths from the start."""
    pieces = music.split("[|]")[:-1]
    return [sum(length(p) for p in pieces[:i + 1]) for i in range(len(pieces))]


def notes(music):
    """Written notes (a chord counts once): each takes one w: syllable."""
    music = re.sub(r'"[^"]*"|![^!]*!|\[K:[^\]]*\]|\[\|\]|\(\d+:\d+:\d+', "", music)
    return len(re.findall(r"\[[^\]]*\]|[_^=]*[A-Ga-g]", music))


def test_long_measures_split_at_invisible_bars(tmp_path):
    xml = tmp_path / "chant.musicxml"
    xml.write_text(CHANT, encoding="utf-8")
    abc = mscz.convert(xml)
    music = bodies(abc)
    # cut at 12 and 18 ticks (4 and 6 eighths): not after "Al-" (mid-word, the piece is short enough),
    # not inside the beam D E or the triplet; the ordinary measure 2 is not cut
    assert bar_times(music["v1"]) == bar_times(music["v2"]) == [4, 6, 10, 14]
    assert "(3:2:3" in music["v1"].split("[|]")[1]  # the whole triplet after the first cut
    assert "C,4- [|] C,2" in music["v2"]  # the held bass note is cut into tied notes
    assert length(music["v1"]) == length(music["v2"]) == 14
    [w] = [line for line in abc.splitlines() if line.startswith("w:")]
    assert w.split()[1:] == ["Al-", "za", "te", "luz", "y", "paz", "fin", "*", "*"]


def test_w_syllables_match_the_notes():
    voice, n = None, 0
    for line in mscz.convert(FIXTURE).splitlines():
        if m := re.match(r"\[V:(\w+)\]$", line):
            voice = m.group(1)
        elif line.startswith("w:"):
            assert len(line[2:].split(" ")) - line[2:].split(" ").count("") == n, (voice, line)
        elif voice:
            n = notes(line)


def test_split_len_odd_gap():
    pieces = mscz.split_len(Fraction(2, 3))  # a triplet eighth
    assert 0 < Fraction(2, 3) - sum(pieces) < Fraction(1, 16)


def test_lyrics():
    text = mscz.lyrics(mscz.convert(FIXTURE))
    # the score spells "Sion" without the accent
    assert "*" not in text and "~" not in text and "-" not in text
    assert re.search(r"\n\n[^\n]*\n1\. Álzate y resplandece", text)
    # a chord line sits above the words, each chord over the syllable it starts on
    first, second = text.splitlines()[:2]
    assert second.startswith("¡Hija de Sion, alégrate") and first.split()[:2] == ["Ab", "Bbm7"]
    assert first.index("Bbm7") == second.index("Sion") + 1 or second[first.index("Bbm7")] != " "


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
