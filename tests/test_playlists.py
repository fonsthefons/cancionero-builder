"""Playlists: song_tags edits, tags.yaml, and the page's save."""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from builder.book import load_book  # noqa: E402
from builder.songs import load_song  # noqa: E402
from importer.playlists import api_data, api_save, set_member  # noqa: E402

SONG = '---\ntitle: {title}\nautor: {autor}\nlink: "https://x.org/a"\nsong_tags:\n  english: []\n---\n\nG\nla la\n'


def test_save_adds_and_removes():
    root = ROOT / "scratch" / "test_playlists"
    shutil.rmtree(root, ignore_errors=True)
    (root / "songs").mkdir(parents=True)
    (root / "book.yaml").write_text("title: T\nstrict_tags: true\n", encoding="utf-8")
    (root / "tags.yaml").write_text("# kept\nenglish:\n  label: English\n", encoding="utf-8")
    one, two = root / "songs" / "one.md", root / "songs" / "two.md"
    one.write_text(SONG.format(title="One", autor="Zed"), encoding="utf-8")
    two.write_text(SONG.format(title="Two", autor="Abba"), encoding="utf-8")
    book = load_book(root)

    result = api_save(book, {"name": "Road Trip", "yes": ["one", "two"], "no": []})
    assert (result["id"], result["changed"]) == ("road_trip", 2)
    assert load_song(one).tags == {"english": [], "playlists": ["road_trip"]}
    assert "# kept" in book.tags_file.read_text(encoding="utf-8")
    data = api_data(book, {})
    assert data["playlists"] == [{"id": "road_trip", "label": "Road Trip"}]
    assert [s["id"] for s in data["songs"]] == ["two", "one"]  # by artist
    assert data["songs"][0]["preview"] == "G\nla la"
    assert (root / "index.html").is_file()

    assert set_member(one, "party", True)
    assert load_song(one).tags["playlists"] == ["road_trip", "party"]
    assert set_member(one, "party", False)
    assert api_save(book, {"name": "Road Trip", "yes": ["two"], "no": ["one"]})["changed"] == 1
    # as before, but for the key the build writes into songs without one
    assert one.read_text(encoding="utf-8").replace("key: G\n", "") == SONG.format(title="One", autor="Zed")
