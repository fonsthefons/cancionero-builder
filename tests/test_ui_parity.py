import json
import sys
from pathlib import Path

from toolbox.panel import parity
from toolbox.panel.schema import build_schema

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cancionero  # noqa: E402


def test_ui_matches_cli_defaults():
    assert parity.check(json.loads((ROOT / "ui.json").read_text())) == []


def test_book_choices_are_the_books_found(tmp_path, monkeypatch):
    """Page and CLI see the same books: the page's list is what find_books finds."""
    for name in ("b-one", "a-two"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "book.yaml").write_text("")
    (tmp_path / "not-a-book").mkdir()
    monkeypatch.setattr(cancionero, "BOOKS_DIR", tmp_path)
    fields = build_schema(cancionero.build_parser())["publish"]
    book = next(f for f in fields if f["dest"] == "book")
    assert book["choices"] == [p.name for p in cancionero.find_books()] == ["a-two", "b-one"]
    # the CLI still takes any name or path
    assert cancionero.build_parser().parse_args(["build", "../elsewhere"]).book == "../elsewhere"
