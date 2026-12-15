"""Tests of the importers that need no internet: cleaning, chord names, song
files, tag answers, lists, PDF helpers."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from builder.book import load_book  # noqa: E402
from builder.songs import Song, load_song  # noqa: E402
from builder.tags import Taxonomy  # noqa: E402
from importer import batch, search, websearch  # noqa: E402
from importer.ask import parse_tag_answer  # noqa: E402
from importer.batch import read_list  # noqa: E402
from importer.fetch import Blocked  # noqa: E402
from importer.chords import Notation, could_be_chord  # noqa: E402
from importer.clean import clean_song  # noqa: E402
from importer.links import set_link  # noqa: E402
from importer.pdf import META_RE, nice_case, split_title  # noqa: E402
from importer.pdf_add import parse_selection  # noqa: E402
from importer.songfile import existing_song, update_song, write_song  # noqa: E402
from importer.websearch import SearchBusy  # noqa: E402


def test_chord_names():
    notation = Notation(["Fm#", "D-E-F#m"])
    assert notation.convert("Fm#") == "F#m"
    assert notation.convert("Cm#7") == "C#m7"
    assert notation.convert("D-E-F#m") == "D-E-F#m"
    assert could_be_chord("D-E-F#m") and not could_be_chord("la-la-la")


def test_clean_keeps_solo_label():
    cleaned = clean_song("Solo: G Am C G\nG        C\nSome words here", from_web=False, intro=False)
    assert cleaned.body.split("\n")[0] == "Solo: G Am C G"


def test_clean_spanish_chords():
    cleaned = clean_song("LAm      SOL\nUna línea de letra", from_web=False, intro=False)
    assert cleaned.body.split("\n")[0] == "Am       G"


def make_book(tmp_path, settings="title: T\n"):
    (tmp_path / "songs").mkdir()
    (tmp_path / "book.yaml").write_text(settings, encoding="utf-8")
    return load_book(tmp_path)


def test_write_song(tmp_path):
    book = make_book(tmp_path, "title: T\ndefault_author: Hakuna\nrecord_added: true\n")
    path = write_song(book, "¿Por qué?", "Hakuna", "2", "https://x.y/z", {"misa": ["entrada"]}, "G\nla")
    assert path.name == "por_que.md"  # the book's own artist: not in the file name
    song = load_song(path)
    assert song.title == "¿Por qué?" and song.autor is None and song.capo == "2" and song.added
    assert song.tags == {"misa": ["entrada"]}
    other = write_song(book, "¿Por qué?", "Otro", None, "", {}, "G\nla")
    assert other.name == "por_que_otro.md"
    assert existing_song(book, "Por qué", "Hakuna") == path
    assert existing_song(book, "Por qué", "Otro") == other
    set_link(other, "https://open.spotify.com/track/abc")
    assert load_song(other).link == "https://open.spotify.com/track/abc"


def test_song_file_round_trip(tmp_path):
    book = make_book(tmp_path)
    template = ROOT / "templates/liturgia/songs/himno_laudes-alegre_la_manana.md"
    path = tmp_path / "songs" / template.name
    path.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    song = load_song(path)
    assert song.melody and song.tab and song.horas
    fields = {name: getattr(song, name) for name in
              ("title", "autor", "capo", "link", "tags", "body", "added", "horas", "melody", "tab", "ignore")}
    update_song(book, path, {**fields, "ignore": ["tab-melody-check"]})
    assert load_song(path) == Song(**{**vars(song), "ignore": ["tab-melody-check"]})
    update_song(book, path, fields)
    assert load_song(path) == song


def test_tag_answer():
    choices = Taxonomy.load(Path("/nonexistent")).choices() + [("misa", None, "Misa"), ("misa", "entrada", "Misa: Entrada")]
    picked = parse_tag_answer("1 2, Navidad, Tiempo litúrgico/Cuaresma", choices)
    assert picked == [("misa", None, None, None), ("misa", "entrada", None, None),
                      ("navidad", None, "Navidad", None),
                      ("tiempo_liturgico", "cuaresma", "Tiempo litúrgico", "Cuaresma")]
    assert isinstance(parse_tag_answer("7", choices), str)


def test_lists(tmp_path):
    plain = tmp_path / "want.txt"
    plain.write_text("Want:\nUno - Artista\nDos\nNOT YET:\nTres\n", encoding="utf-8")
    assert [(w.title, w.artist) for w in read_list(plain, "Want")] == [("Uno", "Artista"), ("Dos", "")]
    ug = tmp_path / "ug.txt"
    ug.write_text("Passenger\nGolden Leaves (ver 3)\nJan 28, 2015\nAll The Little Lights\nFeb 9, 2015 Tab\n",
                  encoding="utf-8")
    items = read_list(ug)
    assert [(w.artist, w.title, w.version, w.added, w.kind) for w in items] == [
        ("Passenger", "Golden Leaves", 3, "2015-01-28", ""),
        ("Passenger", "All The Little Lights", 1, "2015-02-09", "Tab")]


def test_add_list_known_link_and_blocked(tmp_path, monkeypatch):
    book = make_book(tmp_path)

    def choose(book, title, author, log):
        if title == "Two":
            raise Blocked("too many requests")
        draft = SimpleNamespace(title=title, artist=author, capo=None)
        cleaned = SimpleNamespace(body="G\nla", capo=None, notes=[])
        return SimpleNamespace(url="https://x.y/z"), draft, cleaned, ""

    monkeypatch.setattr(batch, "choose_from_search", choose)
    monkeypatch.setattr(batch, "find_link", lambda *a: pytest.fail("searched for a known link"))
    link = "https://open.spotify.com/track/abc"
    wanted = [batch.Wanted("One", "A", link=link), batch.Wanted("Two", "B", link=link)]
    with pytest.raises(Blocked):  # stops the run instead of marking the song uncertain
        batch.add_list(book, tmp_path / "list.txt", wanted=wanted, report=tmp_path / "r.txt", pause=0)
    assert load_song(tmp_path / "songs" / "one_a.md").link == link
    assert "Two - B" not in (tmp_path / "r.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("ug_hits", [[], [search.Result("https://x.y/other", "Unrelated")]])
def test_search_busy_reaches_the_caller(monkeypatch, ug_hits):
    def busy(*a):
        raise SearchBusy("busy")

    monkeypatch.setattr(search, "web_results", busy)
    monkeypatch.setattr(search, "ultimate_guitar", lambda *a: ug_hits)
    with pytest.raises(SearchBusy):  # not a plain FetchError, or the batch never waits
        search.search("Golden", "HUNTR/X", sites=["ultimate_guitar", "cifraclub"])


def test_challenged_search_uses_the_browser(monkeypatch):
    challenge = '<div class="anomaly-modal"></div>'
    monkeypatch.setattr(websearch, "download", lambda url: challenge)
    monkeypatch.setattr(websearch, "browser_download",
                        lambda url: '<a class="result__a" href="https://x.y/song">Song</a>')
    assert websearch.duckduckgo("song") == [websearch.Hit("https://x.y/song", "Song")]
    monkeypatch.setattr(websearch, "browser_download", lambda url: challenge)
    with pytest.raises(SearchBusy):
        websearch.duckduckgo("song")


def test_pdf_helpers():
    assert split_title("12. Title - Some Author") == (12, "Title", "Some Author")
    assert split_title("30. VI - VERÓNICA") == (30, "VERÓNICA", None)
    assert split_title("I Will Follow") == (None, "I Will Follow", None)
    assert nice_case("SOPLA SEÑOR") == "Sopla señor" and nice_case("Mixed Case") == "Mixed Case"
    assert parse_selection("all", 5) == [0, 1, 2, 3, 4]
    assert parse_selection("1-2 4-", 5) == [0, 1, 3, 4]
    assert parse_selection("9", 5) is None


def test_pdf_printed_book():
    # the byline of a printed builder book
    meta = META_RE.fullmatch("Autor: Matt Redman Capo: 0, original 0 Link")
    assert meta.groups() == ("Matt Redman", "0, original 0")
    assert META_RE.fullmatch("Autor: popular Link").groups() == ("popular", None)
    assert META_RE.fullmatch("Autoridad y poder") is None
