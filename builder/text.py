"""Small text helpers shared by the build and the importers."""

import unicodedata

import re


def strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def slug(text):
    """Song file names and tag ids (local copy of toolbox.text.normalize.slug: the CI build has no toolbox)."""
    text = strip_accents(str(text).casefold().replace("'", "").replace("’", ""))
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def humanize(tag_id):
    """Label for an id with no label of its own: 'primer_ciclo' -> 'Primer ciclo'."""
    text = tag_id.replace("_", " ").replace("-", " ").strip()
    return text[:1].upper() + text[1:]


def spanish_sort_key(text):
    """Sort key for Spanish alphabetical order: accents are ignored (é = e,
    ü = u) and case too, but ñ is its own letter, right after n. Punctuation
    is ignored too, so "¿Por qué?" sorts under P and "(Tú) El..." under T."""
    text = unicodedata.normalize("NFC", text).casefold().replace("ñ", "n￿")
    letters = unicodedata.normalize("NFD", text)
    return "".join(c for c in letters if not unicodedata.combining(c) and (c.isalnum() or c in " ￿"))
