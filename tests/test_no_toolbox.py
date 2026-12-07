"""The build path must not need toolbox (CI has none); publish commits carry [skip ci]."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def test_build_imports_without_toolbox():
    code = "import sys; sys.modules['toolbox'] = None; import builder.build, builder.render, builder.text"
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_publish_adds_skip_ci(monkeypatch, tmp_path):
    from builder import create

    (tmp_path / ".git").mkdir()
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return "M x.md" if cmd[:2] == ["git", "status"] else ""

    monkeypatch.setattr(create, "build_book", lambda book: SimpleNamespace(report=lambda b: ""))
    monkeypatch.setattr(create, "run", fake_run)
    create.publish_book(SimpleNamespace(root=tmp_path, url=None), message="Add song", log=lambda *a: None)
    assert ["git", "commit", "-q", "-m", "Add song [skip ci]"] in calls


def test_new_book_has_build_workflow(tmp_path):
    from builder import create

    book = create.create_book("wf", {}, tmp_path, log=lambda _: None)
    assert (book.root / ".github" / "workflows" / "build.yml").read_text(encoding="utf-8") == create.WORKFLOW.read_text(encoding="utf-8")


def test_workflow_folder_is_not_a_book_template(tmp_path):
    import pytest
    from builder import create

    with pytest.raises(create.CreateError) as error:
        create.create_book("wf", {}, tmp_path, template="github", log=lambda _: None)
    assert "github" not in str(error.value).split("found:")[1]


def test_build_takes_a_path(tmp_path):
    import cancionero
    from builder import create

    book = create.create_book("wf", {}, tmp_path, log=lambda _: None)
    assert cancionero.open_book(str(book.root)).root == book.root
