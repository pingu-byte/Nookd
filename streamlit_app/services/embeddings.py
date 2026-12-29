"""Sentence embeddings for books, from the same place as the phone app.

Each book becomes one 384-number vector (gte-small). The model runs in the
Supabase Edge Function "embed-books", which also remembers every book it has
seen and returns the book's genres. So the website needs no model of its own,
starts fast, and scores books with exactly the same numbers as the app.

Vectors are normalised, so cosine similarity is just a dot product.
"""

import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np

LOOKUP_BATCH = 100
AT_ONCE = 3          # calls at a time; the function embeds one new book per call
MAX_DESC_CHARS = 600


def book_text(book):
    """The text that represents a book. Same recipe as the app, so the
    function can reuse what the app already embedded."""
    desc = (book.get("description") or "").strip()
    parts = [
        book.get("title") or "",
        f"by {book['author']}" if book.get("author") else "",
        ", ".join(list(book.get("subjects") or ())[:12]),
        desc[:MAX_DESC_CHARS],
    ]
    return ". ".join(p for p in parts if p)


def _call(client, items):
    """{olid: (vector, genres)} for the books the function could answer."""
    raw = client.functions.invoke("embed-books", {"body": {"books": items}})
    data = json.loads(raw)
    genres = data.get("genres") or {}
    return {
        olid: (np.asarray(vector, dtype=np.float32), tuple(genres.get(olid) or ()))
        for olid, vector in (data.get("vectors") or {}).items()
    }


def lookup(client, olids):
    """Books the function already knows. Unknown ones are left out."""
    out = {}
    for i in range(0, len(olids), LOOKUP_BATCH):
        out.update(_call(client, [{"id": o} for o in olids[i:i + LOOKUP_BATCH]]))
    return out


def embed(client, books):
    """Embeds books, a few at a time. A book that fails is left out."""
    def one(book):
        item = {
            "id": book["olid"],
            "text": book_text(book),
            "genres": list(book.get("subjects") or ()),
            "title": book.get("title") or "",
            "author": book.get("author") or "",
        }
        if book.get("isbn"):
            item["isbn"] = book["isbn"]
        try:
            return _call(client, [item])
        except Exception as error:
            print(f"embed-books failed for {book['olid']}: {error}")
            return {}

    out = {}
    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        for part in pool.map(one, books):
            out.update(part)
    return out
