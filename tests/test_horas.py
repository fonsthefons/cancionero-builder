"""Tests of the Liturgia de las Horas tree (horas.yaml), natural song order, the
Flexa label and `new --template`.

    .venv/bin/python -m pytest tests
"""

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from builder import create  # noqa: E402
from builder.book import load_book  # noqa: E402
from builder.build import build_book, load_book_songs  # noqa: E402
from builder.horas import default_session_songs, fill, load_horas, place  # noqa: E402
from builder.lyrics import lyric_line_html  # noqa: E402
from builder.songs import Song, SongError  # noqa: E402
from test_builder import SONG, write_book  # noqa: E402

HORAS = """\
label: Liturgia de las Horas
parts:
  laudes: &laudes [Apertura, Himno, Benedictus]
  visperas: &visperas [Apertura, Himno, Magnificat]
tree:
  Semana I: &semana
    Domingo:
      Primeras Vísperas: *visperas
      Laudes: *laudes
    Lunes: {Laudes: *laudes, Vísperas: *visperas}
  Semana II: *semana
  Completas:
    Lunes: [Himno, Nunc Dimittis]
"""


@pytest.fixture
def scratch(request):
    """A fresh folder in scratch/ (never the system temp folder)."""
    path = ROOT / "scratch" / "test_horas" / request.node.name
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    return path


def test_tree(scratch):
    (scratch / "horas.yaml").write_text(HORAS, encoding="utf-8")
    tree = load_horas(scratch / "horas.yaml")
    assert tree.label == "Liturgia de las Horas"
    assert [c.label for c in tree.children] == ["Semana I", "Semana II", "Completas"]  # not `parts`
    paths = [part.path for part in tree.parts()]
    assert paths[:3] == ["semana_i/domingo/primeras_visperas/apertura", "semana_i/domingo/primeras_visperas/himno",
                         "semana_i/domingo/primeras_visperas/magnificat"]
    assert "semana_ii/lunes/visperas/magnificat" in paths and "completas/lunes/nunc_dimittis" in paths
    assert tree.unmatched(["Semana I/Domingo/Laudes/Himno", "*visperas/magnificat", "semana_i/*/himno",
                           "semana_i/domingo/laudes/himnno", "semana_iii/*"]) == [
        "semana_i/domingo/laudes/himnno", "semana_iii/*"]
    assert load_horas(scratch / "none.yaml") is None


def test_horas_errors(scratch):
    book = write_book(scratch / "a", songs={"x": SONG.format(title="X", extra="horas: semana_i/lunes/laudes/himno\n")})
    with pytest.raises(SongError, match="no horas.yaml"):
        load_book_songs(book)
    book = write_book(scratch / "b", songs={"x": SONG.format(title="X", extra="horas: [semana_9/*]\n")})
    (book.horas_file).write_text(HORAS, encoding="utf-8")
    with pytest.raises(SongError, match='"semana_9/\\*" matches no part'):
        load_book_songs(book)


def test_horas_contents(scratch):
    book = write_book(scratch, songs={
        "a": SONG.format(title="Benedictus", extra="horas: [semana_i/domingo/laudes/benedictus]\n"),
        "b": SONG.format(title="Abre mis labios", extra="horas: [semana_i/domingo/laudes/apertura]\n"
                                                         "song_tags:\n  misa: [entrada]\n"),
        "c": SONG.format(title="Magnificat", extra='horas: ["*visperas/magnificat"]\n'),
    })
    book.horas_file.write_text(HORAS, encoding="utf-8")
    build_book(book)
    html = (scratch / "index.html").read_text(encoding="utf-8")
    index = html[html.index('<section id="index"'):html.index("</section>", html.index('<section id="index"'))]
    # Horas first, then the tags; parts in horas.yaml order, empty ones left out
    assert index.index('id="horas"') < index.index('id="tag-misa"')
    laudes = index[index.index('id="horas-semana_i-domingo-laudes"'):]
    assert laudes.index("Apertura: 1. Abre mis labios") < laudes.index("Benedictus: 2. Benedictus")
    assert "Himno:" not in index and "horas-completas" not in index
    assert 'id="horas-semana_ii-lunes-visperas"' in index and "Magnificat: 3. Magnificat" in index
    assert '<details class="subtag-index" id="horas-semana_i-domingo"><summary><h4>Domingo</h4>' in index
    nav = html[html.index('<ul class="nav">'):]
    assert '<a class="nav-subtag" href="#horas-semana_ii">Semana II</a>' in nav and "#horas-completas" not in nav


def test_place():
    assert place(["Semana I", "Lunes", "Laudes"], "Laudes") == "Lunes I"
    assert place(["Semana II", "Domingo", "Primeras Vísperas"], "Vísperas") == "Domingo II (primeras)"
    assert place(["Completas", "Domingo (primeras Completas)"], "Completas") == "Domingo (primeras)"
    assert place(["Completas", "Lunes"], "Completas") == "Lunes"


def test_himnos_list_and_folded_all_songs(scratch):
    book = write_book(scratch, songs={
        "a": SONG.format(title="Alfarero", extra="horas: [semana_ii/lunes/laudes/himno, semana_i/lunes/laudes/himno]\n"),
        "b": SONG.format(title="Luz", extra='horas: ["*primeras_visperas/himno", completas/lunes/himno]\n'),
    })
    (scratch / "book.yaml").write_text((scratch / "book.yaml").read_text(encoding="utf-8") + "fold_all_songs: true\n",
                                       encoding="utf-8")
    book.horas_file.write_text(HORAS.replace(
        "tree:", "lists:\n  Himnos: {part: Himno, groups: [Laudes, Vísperas, Completas]}\ntree:"), encoding="utf-8")
    build_book(load_book(scratch))  # reloaded: book.yaml changed
    html = (scratch / "index.html").read_text(encoding="utf-8")
    himnos = html[html.index('id="list-himnos"'):html.index('id="all-songs"')]
    laudes = himnos[himnos.index('id="list-himnos-laudes"'):himnos.index('id="list-himnos-visperas"')]
    assert laudes.index("Lunes I: 1. Alfarero") < laudes.index("Lunes II: 1. Alfarero")  # tree order
    assert "Domingo I (primeras): 2. Luz" in himnos and "Domingo II (primeras): 2. Luz" in himnos
    assert himnos.index('id="list-himnos-completas"') < himnos.index("Lunes: 2. Luz")
    assert '<details class="tag-index" id="all-songs">' in html  # folded (no `open`)
    assert '<a class="nav-tag" href="#list-himnos">Himnos</a>' in html


def test_flexa_label():
    assert lyric_line_html("Flexa: D A") == (
        '<div class="lyric-line chord-inline">Flexa: <span class="chord">D</span> <span class="chord">A</span></div>')


def test_natural_order(scratch):
    book = write_book(scratch, songs={name: SONG.format(title=title, extra="") for name, title in
                                      [("a", "10 Alegre"), ("b", "2 Suplicante"), ("c", "Ave"), ("d", "1 Narrativo")]})
    songs, _ = load_book_songs(book)
    assert [s.title for s in songs] == ["1 Narrativo", "2 Suplicante", "10 Alegre", "Ave"]


def test_new_from_template(scratch, monkeypatch):
    template = scratch / "templates" / "liturgia"
    (template / "songs").mkdir(parents=True)
    (template / "tags.yaml").write_text("misa:\n  label: Misa\n", encoding="utf-8")
    (template / "horas.yaml").write_text(HORAS, encoding="utf-8")
    (template / "songs" / "himno.md").write_text(
        SONG.format(title="Himno", extra="horas: [completas/lunes/himno]\n"), encoding="utf-8")
    (scratch / "other-tags.yaml").write_text("otra:\n  label: Otra\n", encoding="utf-8")
    monkeypatch.setattr(create, "TEMPLATES_DIR", scratch / "templates")
    books = scratch / "books"

    with pytest.raises(create.CreateError, match='no template "nada".*found: liturgia'):
        create.create_book("x", {}, books, template="nada", log=lambda _: None)
    book = create.create_book("lit", {}, books, copy_tags_from=scratch / "other-tags.yaml", template="liturgia",
                              dry_run=True, log=lambda _: None)
    assert (book.root / "tags.yaml").read_text(encoding="utf-8") == "misa:\n  label: Misa\n"  # template wins
    assert (book.root / "horas.yaml").is_file() and (book.root / "songs" / "himno.md").is_file()
    assert 'id="horas-completas-lunes"' in (book.root / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("bad", [
    "default_session: [Laudes]\n",
    "default_session:\n  unknown: {}\n",
    "default_session:\n  defaults: [foo]\n",
    "default_session:\n  defaults: {Benedictus: 123}\n",
    "default_session:\n  hours: [Laudes]\n",
    "default_session:\n  hours: {Laudes: Himno}\n",
    "default_session:\n  hours: {Laudes: [123]}\n",
])
def test_default_session_validation(scratch, bad):
    path = scratch / "horas.yaml"
    path.write_text(HORAS + bad, encoding="utf-8")
    with pytest.raises(SongError, match="default_session"):
        load_horas(path)


def test_default_session_songs():
    tree = load_horas(ROOT / "templates" / "liturgia" / "horas.yaml")

    def mk(song_id, *horas):
        return Song(id=song_id, title=song_id, body="", tags={}, horas=list(horas))

    songs = [
        mk("apertura", "semana_i/domingo/*/apertura", "completas/*/apertura"),
        mk("himno-l", "semana_i/domingo/laudes/himno"),
        mk("salmo-1", "semana_i/domingo/*/salmo_1", "completas/miercoles/salmo_1"),
        mk("cantico", "semana_i/domingo/*/cantico"),
        mk("salmo-2", "semana_i/domingo/*/salmo_2", "completas/miercoles/salmo_2"),
        mk("resp", "semana_i/domingo/*/responsorio", "completas/*/responsorio"),
        mk("benedictus-alt", "semana_i/domingo/laudes/benedictus"),
        mk("benedictus-benedictus", "semana_i/domingo/laudes/benedictus"),
        mk("padre-nuestro", "semana_i/domingo/*/padre_nuestro"),
        mk("mag-alt", "semana_i/domingo/primeras_visperas/magnificat", "semana_i/domingo/segundas_visperas/magnificat"),
        mk("magnificat-magnificat", "semana_i/domingo/segundas_visperas/magnificat"),
        mk("salmo-c", "completas/lunes/salmo"),
        mk("nunc", "completas/*/nunc_dimittis"),
        mk("antifona", "completas/*/antifona_mariana", "completas/lunes/himno"),  # also in Himno -> deduped
    ]
    filled = fill(tree, songs)

    def find_hour(node, target_path, labels=()):
        if node.path == target_path:
            return node, labels
        for child in node.children:
            found = find_hour(child, target_path, labels + (child.label,))
            if found:
                return found
        return None

    # Laudes: omits Responsorio & Padre Nuestro; pins benedictus-benedictus over benedictus-alt
    hour, labels = find_hour(filled, "semana_i/domingo/laudes")
    assert default_session_songs(hour, labels, filled.default_session) == [
        "song-apertura", "song-himno-l", "song-salmo-1", "song-cantico", "song-salmo-2", "song-benedictus-benedictus"
    ]
    # Primeras Vísperas: Salmo 2 before Cántico; pinned magnificat-magnificat absent -> falls back to mag-alt
    hour, labels = find_hour(filled, "semana_i/domingo/primeras_visperas")
    assert default_session_songs(hour, labels, filled.default_session) == [
        "song-apertura", "song-salmo-1", "song-salmo-2", "song-cantico", "song-mag-alt"
    ]
    # Segundas Vísperas: pins magnificat-magnificat over mag-alt
    hour, labels = find_hour(filled, "semana_i/domingo/segundas_visperas")
    assert default_session_songs(hour, labels, filled.default_session) == [
        "song-apertura", "song-salmo-1", "song-salmo-2", "song-cantico", "song-magnificat-magnificat"
    ]
    # Completas (*completas): uses Salmo, omits Responsorio, deduplicates antifona (in Himno & Antífona Mariana)
    hour, labels = find_hour(filled, "completas/lunes")
    assert default_session_songs(hour, labels, filled.default_session) == [
        "song-apertura", "song-antifona", "song-salmo-c", "song-nunc"
    ]
    # Completas (*completas_2): uses Salmo 1 and Salmo 2, omits Responsorio
    hour, labels = find_hour(filled, "completas/miercoles")
    assert default_session_songs(hour, labels, filled.default_session) == [
        "song-apertura", "song-salmo-1", "song-salmo-2", "song-nunc", "song-antifona"
    ]
    # Unmatched labels or empty config -> []
    assert default_session_songs(hour, ("Otro", "Maitines"), filled.default_session) == []
    assert default_session_songs(hour, labels, {}) == []


def test_default_session_button_html(scratch):
    book = write_book(scratch, songs={
        "apertura": SONG.format(title="Abre", extra="horas: [semana_i/domingo/laudes/apertura]\n"),
        "ben-a": SONG.format(title="A Benedictus", extra="horas: [semana_i/domingo/laudes/benedictus]\n"),
        "benedictus-benedictus": SONG.format(title="Z Benedictus", extra="horas: [semana_i/domingo/laudes/benedictus]\n"),
        "resp": SONG.format(title="Resp", extra="horas: [semana_i/lunes/laudes/responsorio]\n"),
        "himno": SONG.format(title="Himno", extra="horas: [completas/lunes/himno]\n"),
    })
    book.horas_file.write_text((ROOT / "templates" / "liturgia" / "horas.yaml").read_text(encoding="utf-8"),
                               encoding="utf-8")
    build_book(book)
    html = (scratch / "index.html").read_text(encoding="utf-8")
    index = html[html.index('<section id="index"'):html.index("</section>", html.index('<section id="index"'))]
    assert ('<details class="subtag-index" id="horas-semana_i-domingo-laudes"><summary><h5>Laudes</h5>'
            '<button type="button" class="horas-session" data-action="session-load" '
            'data-songs="song-apertura,song-benedictus-benedictus">+ default session</button></summary>') in index
    assert ('<details class="subtag-index" id="horas-completas-lunes"><summary><h4>Lunes</h4>'
            '<button type="button" class="horas-session" data-action="session-load" '
            'data-songs="song-himno">+ default session</button></summary>') in index
    # Hour whose only filled part is omitted (Responsorio) and non-hour branches get no button
    assert '<details class="subtag-index" id="horas-semana_i-lunes-laudes"><summary><h5>Laudes</h5></summary>' in index
    assert '<details class="subtag-index" id="horas-semana_i-domingo"><summary><h4>Domingo</h4></summary>' in index
