"""Liturgia de las Horas: an optional horas.yaml with a tree of hours, shown first
in the contents. Songs are placed in its parts with `horas:` in their files.

    label: Liturgia de las Horas
    parts:                 # only holds YAML anchors (&laudes) to reuse lists
      laudes: &laudes [Apertura, Himno, Salmo 1, Benedictus]
    tree:
      Semana I:            # a mapping is a branch
        Domingo:
          Laudes: *laudes  # a list is an hour; its items are its parts

Every node's id is slug(label); a part's slot path joins the ids with "/", e.g.
semana_i/domingo/laudes/himno.

    lists:                 # optional: a section listing one part of every hour
      Himnos: {part: Himno, groups: [Laudes, Vísperas, Completas]}

shows "Himnos" > "Laudes" > "Lunes I: 5. Alfarero del hombre" (see part_list).
"""

import re
from dataclasses import dataclass, field, replace
from fnmatch import fnmatchcase
from pathlib import Path

import yaml

from .songs import SongError
from .text import slug

DEFAULT_LABEL = "Liturgia de las Horas"


@dataclass
class Node:
    label: str
    path: str  # ids joined with "/" ("" for the root)
    children: list = field(default_factory=list)  # an hour's children are its parts
    is_part: bool = False
    songs: list = field(default_factory=list)  # parts only, filled by fill()
    lists: dict = field(default_factory=dict)  # root only: horas.yaml `lists:`
    default_session: dict = field(default_factory=dict)  # root only: horas.yaml `default_session:`

    @property
    def is_hour(self):
        return bool(self.children) and self.children[0].is_part

    def parts(self):
        if self.is_part:
            yield self
        for child in self.children:
            yield from child.parts()

    def unmatched(self, patterns):
        """The patterns (a song's `horas:`) that match no part."""
        paths = [part.path for part in self.parts()]
        return [p for p in patterns if not any(fnmatchcase(path, normalize(p)) for path in paths)]


# Not toolbox.text.normalize: this turns a glob pattern into ids with slug, keeping its * ? [ characters.
def normalize(pattern):
    """'Semana I/Domingo/*' -> 'semana_i/domingo/*': segments without glob
    characters are written as ids. `*` also crosses "/"."""
    return "/".join(s if any(c in s for c in "*?[") else slug(s) for s in str(pattern).split("/"))


def node(label, value, parent_path):
    path = "/".join(filter(None, [parent_path, slug(label)]))
    if isinstance(value, dict):
        return Node(str(label), path, [node(k, v, path) for k, v in value.items()])
    if isinstance(value, list):
        return Node(str(label), path, [Node(str(p), f"{path}/{slug(p)}", is_part=True) for p in value])
    raise SongError(f'horas.yaml: "{label}" must be a mapping (a branch) or a list of parts')


def parse_default_session(raw, path):
    if raw is None:
        return {}
    if not isinstance(raw, dict) or set(raw) - {"defaults", "hours"}:
        raise SongError(f"{path}: `default_session:` may only have `defaults:` and `hours:` mappings")
    defaults = raw.get("defaults")
    hours = raw.get("hours")
    if defaults is not None and (
            not isinstance(defaults, dict) or not all(isinstance(k, str) and k and isinstance(v, str) and v
                                                      for k, v in defaults.items())):
        raise SongError(f"{path}: `default_session.defaults:` must be a `{{Part: song_id}}` mapping")
    if hours is not None and (
            not isinstance(hours, dict) or not all(
                isinstance(k, str) and k and isinstance(v, list) and all(isinstance(p, str) and p for p in v)
                for k, v in hours.items())):
        raise SongError(f"{path}: `default_session.hours:` must be a `{{Group: [Part, ...]}}` mapping")
    return {"defaults": dict(defaults or {}), "hours": {k: list(v) for k, v in (hours or {}).items()}}


def load_horas(path):
    """The tree in horas.yaml (the root Node), or None when the book has none."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise SongError(f"{path}: {e}") from e
    if not isinstance(raw, dict) or not isinstance(raw.get("tree"), dict):
        raise SongError(f"{path}: needs a `tree:` mapping (see builder/horas.py)")
    lists = raw.get("lists") or {}
    if not isinstance(lists, dict) or not all(
            isinstance(v, dict) and v.get("part") and isinstance(v.get("groups"), list) for v in lists.values()):
        raise SongError(f"{path}: `lists:` must be like `Himnos: {{part: Himno, groups: [Laudes, Vísperas]}}`")
    default_session = parse_default_session(raw.get("default_session"), path)
    return Node(str(raw.get("label") or DEFAULT_LABEL), "", [node(k, v, "") for k, v in raw["tree"].items()],
                lists={str(k): {"part": str(v["part"]), "groups": [str(g) for g in v["groups"]]}
                       for k, v in lists.items()},
                default_session=default_session)


WEEK = re.compile(r"semana\s+(\S+)", re.I)


def place(labels, group):
    """Where a part is, from its branch labels without the group's word:
    [Semana I, Lunes, Laudes] -> "Lunes I"; [Semana I, Domingo, Primeras Vísperas] ->
    "Domingo I (primeras)"; [Completas, Domingo (primeras Completas)] -> "Domingo (primeras)"."""
    rest = [" ".join(re.sub(re.escape(group), "", label, flags=re.I).split()).replace("( ", "(").replace(" )", ")")
            for label in labels]
    weeks = [m.group(1) for m in map(WEEK.fullmatch, rest) if m]
    others = [r for r in rest if r and not WEEK.fullmatch(r)]
    head = " ".join(others[:1] + weeks)
    return head + "".join(f" ({r.casefold()})" for r in others[1:])


def part_list(tree, part, groups):
    """[(group, [(place, song)])]: every `part` of the filled tree, in tree order, under
    the first group whose word is in one of its branch labels (empty groups left out)."""
    found = {g: [] for g in groups}

    def walk(node, labels):
        for child in node.children:
            if child.is_part and slug(child.label) == slug(part):
                group = next((g for g in groups if any(g.casefold() in l.casefold() for l in labels)), None)
                if group:
                    found[group].extend((place(labels, group), song) for song in child.songs)
            elif not child.is_part:
                walk(child, labels + [child.label])

    walk(tree, [])
    return [(g, items) for g, items in found.items() if items]


def default_session_songs(hour, labels, config):
    """Song anchors for an hour's `+ default session` button, or [] when unmatched/empty."""
    hours = (config or {}).get("hours") or {}
    group = next((g for g in hours if any(g.casefold() in l.casefold() for l in labels)), None)
    if not group:
        return []
    by_part = {slug(part.label): part for part in hour.children if part.songs}
    defaults = {slug(k): v for k, v in (config.get("defaults") or {}).items()}
    anchors = []
    for part_name in hours[group]:
        key = slug(part_name)
        part = by_part.get(key)
        if not part:
            continue
        pinned = defaults.get(key)
        song = next((s for s in part.songs if s.id == pinned), part.songs[0])
        if song.anchor not in anchors:
            anchors.append(song.anchor)
    return anchors


def fill(tree, songs):
    """Copy of the tree with each part's songs (in song order), keeping only nodes
    with a song somewhere below; None when no song is placed."""
    if tree.is_part:
        found = [song for song in songs if any(fnmatchcase(tree.path, normalize(p)) for p in song.horas)]
        return replace(tree, songs=found) if found else None
    children = [c for c in (fill(child, songs) for child in tree.children) if c]
    return replace(tree, children=children) if children else None
