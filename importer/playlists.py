"""Playlists: subtags of the "playlists" tag, filled in a page (web/playlists/)
that shows the book's songs one at a time, ordered by artist.

    .venv/bin/python cancionero.py playlists <book>     (Ctrl+C stops it)
"""

from pathlib import Path

import yaml

from builder.build import build_book, load_book_songs
from builder.lyrics import BOLD_MARK, clean_line
from builder.songs import SongError, load_song, parse_tags
from builder.tags import add_to_tags_file, yaml_text
from builder.text import slug, spanish_sort_key

from . import editor
from .songfile import book_songs

TAG, LABEL = "playlists", "Playlists"
PAGE = Path(__file__).resolve().parent.parent / "web" / "playlists"
PORT = 8767


def members(tags):
    """The playlist ids in a song's tags as written."""
    return {slug(sub) for tag, subs in tags.items() if slug(tag) == TAG for sub in subs}


def set_member(path, playlist, member):
    """Put the song in the playlist or take it out. Only its song_tags block is
    rewritten. False when it was already so (the file isn't touched)."""
    lines = path.read_text(encoding="utf-8").split("\n")
    end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    start = next((i for i in range(1, end) if lines[i].startswith("song_tags:")), end)
    stop = start
    if start < end:
        stop = start + 1
        while stop < end and lines[stop][:1] in ("", " ", "\t", "-", "#"):
            stop += 1
    tags = parse_tags((yaml.safe_load("\n".join(lines[start:stop])) or {}).get("song_tags"))
    if (playlist in members(tags)) == member:
        return False
    key = next((tag for tag in tags if slug(tag) == TAG), TAG)
    subs = [sub for sub in tags.pop(key, []) if slug(sub) != playlist] + ([playlist] if member else [])
    if subs:
        tags[key] = subs
    block = ["song_tags:"] if tags else []
    for tag, tag_subs in tags.items():
        if tag_subs:
            block += [f"  {yaml_text(tag)}:"] + [f"    - {yaml_text(sub)}" for sub in tag_subs]
        else:
            block.append(f"  {yaml_text(tag)}: []")
    lines[start:stop] = block
    path.write_text("\n".join(lines), encoding="utf-8")
    return True


def preview(body, count=12):
    """The song's first lines, chords included, for the page's card."""
    lines = [clean_line(line).rstrip() for line in body.split("\n")]
    text = "\n".join(line for line in lines if line.strip() != BOLD_MARK).strip("\n")
    return "\n".join(text.split("\n")[:count])


def api_data(book, _):
    taxonomy = load_book_songs(book)[1]
    tag = taxonomy.tags.get(TAG)
    songs = [{"id": path.stem, "title": song.title, "autor": song.autor or book.default_author or "",
              "preview": preview(song.body), "playlists": sorted(members(song.tags))}
             for path, song in book_songs(book)]
    songs.sort(key=lambda s: (spanish_sort_key(s["autor"]), spanish_sort_key(s["title"])))
    return {"playlists": [{"id": i, "label": label} for i, label in tag.subtags.items()] if tag else [],
            "songs": songs}


def api_save(book, data):
    name = editor.text_field(data, "name").strip()
    playlist = slug(name)
    if not playlist:
        editor.fail("the playlist needs a name with letters or digits")
    changes = [(editor.song_path(book, i), wanted)
               for wanted, field in ((True, "yes"), (False, "no"))
               for i in editor.list_field(data, field, str)]
    for path, _ in changes:  # a broken song stops the save before anything is written
        load_song(path)
    if any(wanted for _, wanted in changes):
        add_to_tags_file(book.tags_file, TAG, LABEL, playlist, name)
    changed = sum(set_member(path, playlist, wanted) for path, wanted in changes)
    try:
        report = build_book(book).report(book)
    except SongError as e:  # saved, but the book doesn't build
        report = str(e)
    return {"id": playlist, "changed": changed, "report": report}


def make_server(book, port=0):
    return editor.make_server(book, {"/api/data": api_data},
                              {"/api/save": api_save, "/api/publish": editor.api_publish}, PAGE, {}, port)


def serve(book):
    # a fixed port: the browser keeps the position and unsaved answers per address
    # shortcut: one playlist page at a time; take the port from the book if two are ever needed
    editor.serve(book, lambda b: make_server(b, PORT), "playlist page")
