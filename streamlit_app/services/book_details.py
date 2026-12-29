"""Book descriptions.

Google Books results usually arrive with their description already saved.
Otherwise: Open Library first (for Open Library books), Google Books as a
fallback.

Results are saved in the catalog, so each book is fetched at most once.
"""

import re

import requests
import streamlit as st

from services import db, google_books
from services.book_search import HEADERS

OPEN_LIBRARY_URL = "https://openlibrary.org"


def _clean_open_library(text):
    """Drop the source notes and link lists Open Library often appends."""
    text = re.split(r"\n-{3,}", text)[0]                     # "----------" footer
    text = re.sub(r"^\s*\[\d+\]:\s*\S+\s*$", "", text, flags=re.M)  # [1]: http...
    text = re.sub(r"\[([^\]]+)\]\[\d+\]", r"\1", text)        # [label][1] -> label
    text = re.sub(r"\(\s*\[?source\]?[^)]*\)", "", text, flags=re.I)
    return text.strip()


def fetch_open_library(olid):
    if not olid or google_books.is_google_id(olid):
        return ""
    r = requests.get(f"{OPEN_LIBRARY_URL}{olid}.json", headers=HEADERS, timeout=10)
    r.raise_for_status()
    desc = r.json().get("description") or ""
    # Either a plain string or {"type": "/type/text", "value": "..."}
    if isinstance(desc, dict):
        desc = desc.get("value", "")
    return _clean_open_library(desc)


def fetch_google_books(book):
    olid = book.get("olid")
    if google_books.is_google_id(olid):
        return google_books.get_volume(olid)["description"]
    return google_books.find_description(book.get("title"), book.get("author"))


def get_description(book):
    """Return the book's description ('' if none could be found)."""
    olid = book.get("olid")
    cached = db.get_description(olid)
    if cached is not None:
        return cached

    desc, failed = "", False
    for fetch in (
        lambda: fetch_open_library(olid),
        lambda: fetch_google_books(book),
    ):
        try:
            desc = fetch()
        except (requests.RequestException, ValueError):
            failed = True
        if desc:
            break

    # Save the result, but don't remember "no description" after a
    # network error, so it's retried next time.
    if desc or not failed:
        db.set_description(olid, desc)
    return desc


@st.cache_data(ttl=24 * 3600, max_entries=2000, show_spinner=False)
def _details(olid):
    """Raises on a network error, so only real answers are remembered."""
    if google_books.is_google_id(olid):
        return google_books.get_volume(olid)
    r = requests.get(f"{OPEN_LIBRARY_URL}{olid}.json", headers=HEADERS, timeout=10)
    r.raise_for_status()
    work = r.json()
    return {
        "subtitle": work.get("subtitle"),
        "published": work.get("first_publish_date"),
        "subjects": tuple(work.get("subjects") or ())[:8],
    }


def get_details(book):
    """Subtitle, publisher, publish date, language, ISBN and categories.
    Anything can be missing; {} if the lookup failed."""
    try:
        return _details(book["olid"])
    except (requests.RequestException, ValueError):
        return {}
