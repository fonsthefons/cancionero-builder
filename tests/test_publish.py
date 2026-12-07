"""publish_book pulls first (the phone editor and the Action commit to the book repo),
with a bare repo in scratch/ as the remote.

    .venv/bin/python -m pytest tests
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from builder import create  # noqa: E402
from builder.book import load_book  # noqa: E402
from builder.build import build_book  # noqa: E402
from builder.create import CreateError, publish_book  # noqa: E402
from test_builder import SONG, write_book  # noqa: E402

quiet = lambda *a: None  # noqa: E731


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def configure(repo):
    for key, value in (("user.name", "Test"), ("user.email", "t@t"), ("commit.gpgsign", "false")):
        git(repo, "config", key, value)


@pytest.fixture
def scratch(request):
    path = ROOT / "scratch" / "test_publish" / request.node.name
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    return path


@pytest.fixture
def repos(scratch):
    """(local book, a second clone standing for the phone editor / Action), sharing a bare remote."""
    remote = scratch / "remote.git"
    git(scratch, "init", "-q", "--bare", "-b", "main", str(remote))
    book = write_book(scratch / "local", songs={"a": SONG.format(title="A", extra=""),
                                                 "b": SONG.format(title="B", extra="")})
    build_book(book)
    git(book.root, "init", "-q", "-b", "main")
    configure(book.root)
    git(book.root, "add", "-A")
    git(book.root, "commit", "-q", "-m", "first")
    git(book.root, "remote", "add", "origin", str(remote))
    git(book.root, "push", "-q", "-u", "origin", "main")
    git(scratch, "clone", "-q", str(remote), "other")
    configure(scratch / "other")
    return book, scratch / "other"


def edit(path, old, new):
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


def push_from_other(other, song, text):
    edit(other / "songs" / song, "la la la", text)
    build_book(load_book(other))  # the Action rebuilds index.html too
    git(other, "commit", "-qam", "phone edit")
    git(other, "push", "-q")


def test_remote_ahead_and_local_edit_both_kept(repos):
    book, other = repos
    push_from_other(other, "b.md", "from the phone")
    edit(book.root / "songs" / "a.md", "la la la", "from the mac")
    build_book(book)  # index.html changed here as well: must not conflict
    assert publish_book(book, message="Update A", log=quiet)
    assert "from the mac" in (book.root / "songs" / "a.md").read_text(encoding="utf-8")
    assert "from the phone" in (book.root / "songs" / "b.md").read_text(encoding="utf-8")
    assert "from the phone" in (book.root / "index.html").read_text(encoding="utf-8")
    assert "from the mac" in git(book.root, "show", "origin/main:songs/a.md")


def test_same_song_both_sides_stops_and_keeps_local_edit(repos):
    book, other = repos
    push_from_other(other, "a.md", "from the phone")
    edit(book.root / "songs" / "a.md", "la la la", "from the mac")
    with pytest.raises(CreateError, match="changed here and on GitHub in: songs/a.md"):
        publish_book(book, message="Update A", log=quiet)
    assert "from the mac" in (book.root / "songs" / "a.md").read_text(encoding="utf-8")


def test_rejected_push_then_action_commit_still_publishes(repos):
    book, other = repos
    edit(book.root / "songs" / "a.md", "la la la", "from the mac")
    build_book(book)
    git(book.root, "commit", "-qam", "local commit, push rejected")
    push_from_other(other, "b.md", "from the phone")  # both sides changed index.html/sw.js
    assert publish_book(book, message="Update A", log=quiet)
    assert "from the mac" in git(book.root, "show", "origin/main:songs/a.md")
    assert "from the phone" in git(book.root, "show", "origin/main:songs/b.md")


def test_no_remote_no_pull(scratch, monkeypatch):
    book = write_book(scratch / "book", songs={"a": SONG.format(title="A", extra="")})
    git(book.root, "init", "-q", "-b", "main")
    configure(book.root)
    git(book.root, "add", "-A")
    git(book.root, "commit", "-q", "-m", "first")
    calls, real_run = [], create.run
    monkeypatch.setattr(create, "run", lambda cmd, **kw: calls.append(cmd) or real_run(cmd, **kw))
    assert publish_book(book, message="Build", log=quiet)
    assert not any("pull" in cmd for cmd in calls)
