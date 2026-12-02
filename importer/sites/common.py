"""What site readers return, and helpers they share."""

import html
import re
from dataclasses import dataclass

from toolbox.text.html import html_to_text


class SiteError(Exception):
    pass


@dataclass
class Draft:
    """A song as read from a site, before cleaning."""

    title: str | None
    artist: str | None
    text: str
    marked: bool  # chords wrapped as [ch]Am[/ch]
    capo: str | None = None
    url: str | None = None  # the page it was read from (set by read.py)


@dataclass
class Follow:
    """The song is on another page (e.g. a list of versions)."""

    url: str


def strip_tags(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def pre_text(fragment, is_chord):
    """Text of an HTML fragment, with the contents of chord tags marked [ch]..[/ch].

    `is_chord(tag, attrs)` says whether a tag wraps a chord name. <br> is a newline.
    """
    # skip=(): this reader never dropped script/style contents
    return html_to_text(fragment, skip=(), wrap=lambda tag, attrs: ("[ch]", "[/ch]") if is_chord(tag, attrs) else None)
