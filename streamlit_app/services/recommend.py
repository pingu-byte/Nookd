"""For you: personal picks, ranked the same way as in the phone app.

1. Your books -> embeddings and genres (services/embeddings.py).
2. TasteModel learns from your ratings and notes (services/taste_model.py).
3. Candidates: books by authors and in genres you like (Google Books first,
   Open Library as a fallback), drawn at random from your favourites so
   every refresh is different.
4. Candidates are embedded and ranked, with a little random "shake" so the
   order is fresh while books the model likes a lot still come first.
"""

import random
import re
from concurrent.futures import ThreadPoolExecutor

import requests

from services import book_details, google_books
from services.book_search import HEADERS, SEARCH_URL, _parse
from services.embeddings import embed, lookup
from services.taste_model import (
    MIN_RATINGS, TasteModel, author_key, genre_key, labelled, search_weight, usable_genre,
)

DUPLICATE_SIM = 0.80   # same author + this cosine similarity = same book
MAX_SHELF_BOOKS = 80   # most recent books used for learning
PER_QUERY = 8          # candidates kept from each search
SHAKE = 0.35           # how much randomness is added (in stars)
PER_SECTION = 6
FIELDS = "key,title,author_name,cover_i,number_of_pages_median,first_publish_year,subject"


# ---------- Telling books apart ----------

# Words that mark an edition, not a different book
EDITION_WORDS = re.compile(
    r"\b(a novel|the novel|novel|edition|deluxe|anniversary|illustrated|annotated|"
    r"unabridged|abridged|paperback|hardcover|mass market|collector'?s|special|"
    r"revised|expanded|updated|classics?|penguin|vintage|movie tie-?in|tie-?in|"
    r"large print|ebook|\d+(st|nd|rd|th)|"
    r"spanish|french|german|italian|portuguese|english|version|translation)\b"
)
ARTICLES = re.compile(r"^(the|a|an)\s+")
NAME_SUFFIXES = {"md", "phd", "jr", "sr", "ii", "iii", "dr"}


def _norm_title(title):
    """'The Body Keeps the Score: Brain, Mind...' -> 'body keeps the score'."""
    t = (title or "").lower()
    t = re.sub(r"[(\[].*?([)\]]|$)", " ", t)   # (Serie Azul), [Paperback]
    t = re.split(r":| - | – | — ", t)[0]       # subtitles
    t = EDITION_WORDS.sub(" ", t)
    t = re.sub(r"[^a-z0-9가-힣]+", " ", t).strip()
    return ARTICLES.sub("", t).strip()


def _author(book):
    """First author's last name: 'Bessel A. van der Kolk M.D.' -> 'kolk'.
    Handles 'Hoover, Colleen' style too (comma-separated = last name first
    only when the part before the comma is a single word)."""
    raw = (book.get("author") or "").lower()
    first = raw.split(",")[0]
    words = [w for w in re.sub(r"[^a-z가-힣 ]+", " ", first).split() if w not in NAME_SUFFIXES and len(w) > 1]
    if len(words) == 1:
        return words[0]        # "Hoover, Colleen" or a one-word name
    return words[-1] if words else ""


def _keys(book):
    """Keys that identify a book across editions and publishers.

    One (title, author) key per title part, so "El cuento número trece /
    The Thirteenth Tale" matches the English book, plus a title-only key
    for titles distinctive enough (2+ words) to match without the author.
    """
    parts = re.split(r"\s[/|=]\s", book.get("title") or "")
    titles = {_norm_title(p) for p in parts} - {""}
    keys = {(t, _author(book)) for t in titles}
    keys |= {(t, "*") for t in titles if len(t.split()) >= 2}
    return keys


# ---------- Candidates ----------

def _search_ol(query, limit):
    params = {"q": query, "limit": limit, "fields": FIELDS, "sort": "rating", "lang": "en"}
    r = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=20)
    r.raise_for_status()
    books = []
    for d in r.json().get("docs", []):
        if d.get("key"):
            b = _parse(d)
            b["subjects"] = tuple(d.get("subject", []))[:15]
            books.append(b)
    return books


def _google_en(query, limit, start=0):
    """Google Books search, English editions only."""
    params = google_books._params(
        q=query, maxResults=min(limit, 40), printType="books", langRestrict="en",
        startIndex=start,
    )
    r = requests.get(google_books.VOLUMES_URL, params=params, timeout=10)
    r.raise_for_status()
    return [
        google_books.parse(i) for i in r.json().get("items", [])
        if i.get("id") and i.get("volumeInfo", {}).get("language") == "en"
    ]


def _search(google_query, ol_query, limit=40, start=0):
    """Google Books (comes with descriptions); Open Library if that fails."""
    try:
        found = _google_en(google_query, limit, start)
        if len(found) < 6 and start:  # a later page can be nearly empty
            found = _google_en(google_query, limit)
        if found:
            return found
    except (requests.RequestException, ValueError):
        pass
    try:
        return _search_ol(ol_query, limit)
    except requests.RequestException:
        return []


def draw(scores, pool, count):
    """`count` names at random from the `pool` best; a higher score means a
    better chance."""
    best = sorted((k for k in scores if scores[k] > 0), key=lambda k: -scores[k])[:pool]
    picked = []
    while best and len(picked) < count:
        name = random.choices(best, weights=[scores[k] for k in best])[0]
        best.remove(name)
        picked.append(name)
    return picked


def favourites(books):
    """({author: score}, {genre: score}) for choosing what to search."""
    authors, genres = {}, {}
    names = {}  # "thrillers" -> "Thrillers"
    for b in books:
        w = search_weight(b)
        author = (b["author"] or "").split(",")[0].strip()
        if author:
            authors[author] = authors.get(author, 0) + w
        for g in b["genres"]:
            if usable_genre(g):
                name = names.setdefault(genre_key(g), g.strip())
                genres[name] = genres.get(name, 0) + w
    return authors, genres


def gather_candidates(books, owned_keys):
    """Books to rank. Each remembers the search that found it in "source"."""
    authors, genres = favourites(books)
    queries = [("author", a, f'inauthor:"{a}"', f'author:"{a}"', 0) for a in draw(authors, 6, 3)]
    queries += [
        ("subject", g, f'subject:"{g}"', f'subject:"{g}"', random.randrange(3) * 20)
        for g in draw(genres, 8, 3)
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda q: _search(q[2], q[3], start=q[4]), queries))

    out, seen = [], set(owned_keys)
    for (kind, name, *_), found in zip(queries, results):
        random.shuffle(found)
        kept = 0
        for b in found:
            keys = _keys(b)
            if not b.get("cover_url") or not keys or keys & seen:
                continue
            seen |= keys
            out.append({**b, "source": (kind, name)})
            kept += 1
            if kept == PER_QUERY:
                break
    return out


# ---------- Your books ----------

def _with_details(book):
    """Add categories, ISBN and description to a book the function hasn't seen."""
    details = book_details.get_details(book)
    try:
        description = book.get("description") or book_details.get_description(book)
    except Exception:  # title, author and genres still work
        description = ""
    return {**book, "subjects": details.get("subjects") or (),
            "isbn": details.get("isbn"), "description": description}


def _embedded(books, vectors):
    """Only the books that have a vector, with vector and genres filled in."""
    return [
        {**b, "vector": vectors[b["olid"]][0], "genres": vectors[b["olid"]][1]}
        for b in books if b["olid"] in vectors
    ]


def drop_other_editions(ranked, mine):
    """Same author and nearly the same text as a book you own or a better pick."""
    by_author = {}
    for b in mine:
        by_author.setdefault(author_key(b["author"]), []).append(b["vector"])
    kept = []
    for c in ranked:
        same = by_author.setdefault(author_key(c["author"]), [])
        if any(float(c["vector"] @ v) >= DUPLICATE_SIM for v in same):
            continue
        same.append(c["vector"])
        kept.append(c)
    return kept


# ---------- The feed ----------

def build_sections(ranked, mine, shelf):
    """[(kind, name, books)]. Each book shows up in one section only."""
    used, sections = set(), []

    def add(kind, name, books, at_least=2):
        picks = [b for b in books if b["olid"] not in used][:PER_SECTION]
        if len(picks) >= at_least:
            used.update(b["olid"] for b in picks)
            sections.append((kind, name, picks))
            return True
        return False

    add("top", "", ranked, at_least=1)
    top, sections = sections, []

    loved = list({b["title"] for b in mine if b["rating"] >= 4})
    random.shuffle(loved)
    for title in loved:
        if add("because", title, [b for b in ranked if b["because"] == title]):
            break

    for kind, name in dict.fromkeys(b["source"] for b in ranked):
        add(kind, name, [b for b in ranked if b["source"] == (kind, name)])

    known = {author_key(b["author"]) for b in shelf}
    add("discover", "", [b for b in ranked if author_key(b["author"]) not in known])

    random.shuffle(sections)
    return top + sections


def rated_count(books):
    """Books that count as rated: stars, or on Not for me."""
    return len(labelled(books))


def recommend(client, shelf, note_counts):
    """(sections, info). `client` is the visitor's own Supabase client.

    info has n_rated and, once the rating model is good enough to use,
    loo_mae / baseline_mae / alpha.
    """
    info = {"n_rated": rated_count(shelf)}
    if info["n_rated"] < MIN_RATINGS:
        return [], info

    useful = [
        {**b, "notes": note_counts.get(b["id"], 0)} for b in shelf
        if b["rating"] or b["status"] != "Want to read"
    ][:MAX_SHELF_BOOKS]

    vectors = lookup(client, [b["olid"] for b in useful])
    unknown = [b for b in useful if b["olid"] not in vectors]
    if unknown:
        with ThreadPoolExecutor(max_workers=6) as pool:
            vectors.update(embed(client, list(pool.map(_with_details, unknown))))
    mine = _embedded(useful, vectors)

    model = TasteModel.learn(mine)
    if model is None:
        return [], info
    if model.useful_model:
        m = model.useful_model
        info.update(alpha=m.alpha, loo_mae=m.loo_mae, baseline_mae=m.baseline_mae)

    owned_keys = set().union(*(_keys(b) for b in shelf))
    found = gather_candidates(mine, owned_keys)
    candidates = _embedded(found, embed(client, found))

    ranked = drop_other_editions(model.rank(candidates), mine)
    ranked.sort(key=lambda c: -(c["score"] + random.gauss(0, SHAKE)))
    return build_sections(ranked, mine, shelf), info
