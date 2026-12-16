"""The song editor: a page (web/editor/) served on this computer only, to add
and change a book's songs in the browser. Uses the same cleaning, searching and
song files as importer/add.py, without its questions.

    .venv/bin/python cancionero.py edit <book>     (Ctrl+C stops it)

Changes (POST) need the X-Token header: the page gets the token when it loads,
so other web pages open in the browser can't change the book.
"""

import html
import mimetypes
import re
import secrets
import threading
import webbrowser
from pathlib import Path

import yaml
from toolbox.panel.http import serve as serve_http

from builder.build import build_book, load_book_songs
from builder.create import CreateError, publish_book, sync_book
from builder.lyrics import LONG_LINE, LABEL_RE, BOLD_MARK, clean_line, is_chord_line, is_tablature
from builder.songs import SongError, load_song, parse_semitono
from builder.tags import Taxonomy
from builder.text import slug

from .add import suggested_title
from .ask import save_tags
from .clean import clean_song
from .fetch import Blocked, FetchError
from .language import detect
from .read import read_song_any_way
from .search import search
from .sites import SiteError
from .songfile import (alias_for, book_songs, existing_song, is_web_link, load_aliases, remember_alias,
                       update_song, write_song)
from .spotify import find_tracks
from .youtube import find_video

WEB = Path(__file__).resolve().parent.parent / "web"
EDITOR = WEB / "editor"
SHARED = {"abcjs-basic-min.js": WEB / "vendor", "melody.js": WEB / "js", "transpose.js": WEB / "js",
          "formula-core.js": WEB / "js"}
SEMITONO_SIZES = {"semitonos_2": 2, "semitonos_3": 3, "semitonos_4": 4}  # as formula.js SEMITONO_BARS


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(body)
        self.status, self.body = status, body


def fail(message, status=400):
    raise ApiError(status, {"error": message})


# ---------- song text as rows ----------

def rows(body):
    """The body as the editor shows it: [{chords: [[col, name]], lyric}] for a chord
    line over its lyric line (lyric None: chords alone) and a lyric line alone
    (chords []); a chord line is one as the book sees it (is_chord_line), each of
    its words (marks like - | (x2) too) an item at its column. {text} for blank,
    label and tablature lines. A chord line's tabs count as TAB_WIDTH spaces, as in
    the book (editor.css shows lyric tabs that wide too). ** lines aren't rows: the non-blank rows between
    them get bold: true (editor.js writes the ** lines back)."""
    found, pending, bold = [], None, False

    def add(row):
        if bold and row.get("text", "x").strip():
            row["bold"] = True
        found.append(row)

    for raw in body.split("\n"):
        line = clean_line(raw)
        if line.strip() == BOLD_MARK:
            if pending is not None:
                add({"chords": pending, "lyric": None})
            pending, bold = None, not bold
            continue
        chords = is_chord_line(line)  # the book's test first (builder/lyrics.py verse_html)
        special = not chords and (not line.strip() or LABEL_RE.fullmatch(line)
                                  or any(is_tablature(word) for word in line.split()))
        if pending is not None and (special or chords):
            add({"chords": pending, "lyric": None})
            pending = None
        # a chord line as the book sees it; its marks (-, |, (x2)) are items too, so they are written back.
        # Columns from the cleaned line: tabs are TAB_WIDTH spaces there, as in the book.
        if special:
            add({"text": raw})
        elif chords:
            pending = [[m.start(), m.group()] for m in re.finditer(r"\S+", line)]
        else:
            add({"chords": pending or [], "lyric": raw})
            pending = None
    if pending is not None:
        add({"chords": pending, "lyric": None})
    return found


def song_text(book, body, capo=None, notes=()):
    return {"body": body, "capo": capo, "notes": list(notes),
            "language": detect(body)[0] if book.language_tags else None, "rows": rows(body)}


# ---------- the API ----------

def taxonomy_of(book):
    try:
        return load_book_songs(book)[1]
    except SongError:  # some song is broken: tags.yaml only
        return Taxonomy.load(book.tags_file, strict=book.strict_tags)


def song_path(book, song_id):
    """Path of one of the book's songs; anything else (../, unknown) is refused."""
    paths = {path.stem: path for path in book.songs_dir.glob("*.md")}
    if song_id not in paths:
        fail("there is no such song", 404)
    return paths[song_id]


def api_book(book, _):
    taxonomy = taxonomy_of(book)
    choices = taxonomy.choices()
    if book.strict_tags:  # as ask_tags: only flat tags and subtags
        choices = [c for c in choices if c[1] is not None or taxonomy.tags[c[0]].is_flat]
    return {"title": book.title, "default_author": book.default_author, "strict_tags": book.strict_tags,
            "psalm_tags": book.psalm_tags,
            "has_horas": book.horas_file.exists(), "long_line": LONG_LINE,
            "tags": [{"tag": tag, "sub": sub, "label": label} for tag, sub, label in choices],
            "songs": [{"id": path.stem, "title": song.title, "autor": song.autor,
                       "lyrics": [r.get("lyric") or r.get("text") for r in rows(song.body) if r.get("lyric") or r.get("text")]}
                      for path, song in book_songs(book)]}


def api_song(book, query):
    song = load_song(song_path(book, query.get("id", "")))
    return {"id": song.id, "title": song.title, "autor": song.autor, "capo": song.capo, "link": song.link,
            "added": song.added, "tags": song.tags, "horas": song.horas, "melody": song.melody,
            "tab": song.tab, "ignore": song.ignore, "semitono": song.semitono, "body": song.body}


def api_formulas(book, _):
    """The book's semitonos for the editor's Semitono panel: [{id, title, size, chords, flexa, abc}].
    As formula.js formulaBars reads them: the first chord line split on "|", the "Flexa:" line;
    only those with one bar per size. None without psalm_tags and formula_tag."""
    if not (book.psalm_tags and book.formula_tag):
        return []
    found = []
    for path, song in book_songs(book):
        size = next((SEMITONO_SIZES[sub] for sub in song.tags.get(book.formula_tag, []) if sub in SEMITONO_SIZES), 0)
        lines = [clean_line(line) for line in song.body.split("\n")]
        labels = [m for m in map(LABEL_RE.fullmatch, lines) if m]
        chords = next((line for line in lines if not LABEL_RE.fullmatch(line) and is_chord_line(line)), "")
        bars = [bar.split() for bar in chords.split("|")] if chords else []
        flexa = next((m.group(2).split() for m in labels if m.group(1).strip().lower() == "flexa:"), None)
        if size and len(bars) == size:
            found.append({"id": path.stem, "title": song.title, "size": size, "chords": bars, "flexa": flexa,
                          "abc": song.melody})
    return found


def api_rows(book, data):
    return song_text(book, text_field(data, "body"))


def api_paste(book, data):
    cleaned = clean_song(text_field(data, "text"), marked=False, ask=lambda line: True, from_web=False)
    return song_text(book, cleaned.body, cleaned.capo, cleaned.notes)


def api_fetch(book, data):
    link = text_field(data, "link").strip()
    if not is_web_link(link):  # read_song also opens files: only web pages from here
        fail("the link must start with https://")
    try:
        draft = read_song_any_way(link, sites=book.sites)
    except Blocked:
        fail("this site only lets real browsers in and the browser engine isn't installed; "
             "copy the song and paste it instead", 409)
    except (FetchError, SiteError, OSError) as e:
        fail(f"couldn't read the song: {e}")
    cleaned = clean_song(draft.text, marked=draft.marked)
    site_artist = (draft.artist or "").strip()
    return {**song_text(book, cleaned.body, draft.capo or cleaned.capo, cleaned.notes),
            "title": suggested_title(book, draft),
            "artist": alias_for(site_artist, load_aliases(book)) if site_artist else "",
            "site_artist": site_artist}


def api_search(book, data):
    try:
        results = search(text_field(data, "title"), text_field(data, "artist"), sites=book.sites)
    except FetchError as e:
        fail(f"couldn't search: {e}", 502)
    return [{"url": r.url, "site": r.site_name, "label": r.label} for r in results]


def api_links(book, data):
    """As ask_link: Spotify tracks, else a YouTube video."""
    title, autor = text_field(data, "title"), text_field(data, "autor")
    try:
        tracks = [{"url": t.url, "label": t.label} for t in find_tracks(title, autor)]
    except FetchError:
        tracks = []
    video = None
    if not tracks:
        try:
            video = find_video(title, autor)
        except FetchError:
            pass
    return {"spotify": tracks, "youtube": video or None}


def api_save(book, data):
    title = text_field(data, "title").strip()
    if not title:
        fail("the song needs a title")
    autor = text_field(data, "autor").strip() or None
    picked = []
    for item in list_field(data, "tags", list):
        tag, sub, tag_label, sub_label = (list(item) + [None] * 4)[:4]
        if not slug(tag or "") or (sub and not slug(sub)):
            fail(f'"{tag}" isn\'t a tag name (use letters or digits)')
        picked.append((slug(tag), slug(sub) if sub else None, tag_label or None, sub_label or None))
    taxonomy = taxonomy_of(book)
    if book.strict_tags and any(p[0] not in taxonomy.tags or (p[1] and p[1] not in taxonomy.tags[p[0]].subtags)
                                for p in picked):
        fail("this book only takes the tags listed in tags.yaml (book.yaml strict_tags)")
    fields = {"title": title, "autor": autor, "capo": text_field(data, "capo").strip() or None,
              "link": text_field(data, "link").strip(), "body": text_field(data, "body"),
              "horas": list_field(data, "horas", str), "melody": text_field(data, "melody"),
              "tab": text_field(data, "tab"), "ignore": list_field(data, "ignore", str)}

    if data.get("id"):
        path = song_path(book, str(data["id"]))
        old = load_song(path)
        # a page that doesn't send semitono (an older one) keeps the song's
        fields["semitono"] = parse_semitono(data["semitono"]) if "semitono" in data else old.semitono
        update_song(book, path, {**fields, "tags": save_tags(book, taxonomy, picked), "added": old.added,
                                 "key": old.key, "score": old.score})
    else:
        found = existing_song(book, title)
        if found and not data.get("force"):
            raise ApiError(409, {"exists": found.name})
        fields["semitono"] = parse_semitono(data.get("semitono"))  # first: an invalid one changes nothing
        site_artist = text_field(data, "site_artist").strip()
        aliases = load_aliases(book)
        if site_artist and autor and autor != alias_for(site_artist, aliases) and autor != site_artist:
            remember_alias(book, site_artist, autor)
        tags = save_tags(book, taxonomy, picked)
        path = write_song(book, **{**fields, "tags": tags})
    try:
        report = build_book(book).report(book)
    except SongError as e:  # saved, but the book (this or another song) doesn't build
        report = str(e)
    return {"id": path.stem, "file": path.name, "report": report}


def api_publish(book, _):
    output = []
    try:
        publish_book(book, log=output.append)
    except (CreateError, SongError) as e:
        output.append(f"Couldn't publish: {e}")
    return {"output": "\n".join(output)}


def text_field(data, name):
    value = data.get(name)
    if value is not None and not isinstance(value, str):
        fail(f"{name} must be text")
    return value or ""


def list_field(data, name, kind):
    value = data.get(name) or []
    if not isinstance(value, list) or not all(isinstance(v, kind) for v in value):
        fail(f"{name} must be a list")
    return value


GET_API = {"/api/book": api_book, "/api/song": api_song, "/api/formulas": api_formulas}
POST_API = {"/api/rows": api_rows, "/api/paste": api_paste, "/api/fetch": api_fetch, "/api/search": api_search,
            "/api/links": api_links, "/api/save": api_save, "/api/publish": api_publish}


# ---------- the server ----------

def make_server(book, gets=GET_API, posts=POST_API, folder=EDITOR, shared=SHARED, port=0):
    """A page's server (by default the editor's) on a local port, 0: any free one (not started yet)."""
    token, lock = secrets.token_urlsafe(16), threading.Lock()

    def reply(req, function, data):
        try:
            req.json(function(book, data))
        except ApiError as e:
            req.json(e.body, e.status)
        except (SongError, yaml.YAMLError) as e:
            req.json({"error": str(e)}, 400)
        except Exception as e:  # the page shows it instead of waiting forever
            req.json({"error": f"{type(e).__name__}: {e}"}, 500)

    def get_api(function):
        return lambda req: reply(req, function, {k: v[0] for k, v in req.query.items()})

    def post_api(function):
        def route(req):
            if not secrets.compare_digest(req.headers.get("X-Token", "").encode(), token.encode()):
                return req.json({"error": "wrong or missing X-Token"}, 403)
            with lock:  # one change at a time
                reply(req, function, req.read_json())
        return route

    def page(req):
        text = (folder / "index.html").read_text(encoding="utf-8")
        text = text.replace("{{TOKEN}}", token).replace("{{BOOK}}", html.escape(book.title))
        req.reply(text.encode("utf-8"), "text/html; charset=utf-8")

    def static(path):
        return lambda req: req.reply(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    routes = {f"GET {path}": get_api(f) for path, f in gets.items()}
    routes.update({f"POST {path}": post_api(f) for path, f in posts.items()})
    routes["GET /"] = page
    files = {p.name: p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}
    routes.update({f"GET /static/{name}": static(path) for name, path in
                   {**files, **{n: d / n for n, d in shared.items()}}.items()})
    server = serve_http(routes, port)
    server.token = token
    return server


def serve(book, server_for=make_server, what="song editor"):
    """Open a page (by default the editor) in the browser and serve it until Ctrl+C."""
    try:
        sync_book(book)
    except CreateError as e:  # still edit; publish stops until it's fixed
        print(f"Warning: {e}")
    server = server_for(book)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"The {what} of {book.title} is open in your browser: {url}\nPress Ctrl+C here to stop it.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEditor stopped.")
    finally:
        server.server_close()
