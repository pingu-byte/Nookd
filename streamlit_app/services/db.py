"""Storage.

Your shelves, ratings, progress and notes live in Supabase, in the same tables
as the phone app (user_books, book_notes, reading_logs, profiles), so both
always show the same thing.

The SQLite file only remembers books people searched for, to make search
faster. It holds nothing personal, and it's fine if a server restart deletes it.
"""

import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from services import auth, supa

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "bookshelf.db"
STATUSES = ["Want to read", "Reading", "Read", "Not for me"]
RATED_SHELVES = ("Read", "Not for me")  # where you can give stars, like the app
KEEP_SECONDS = 60  # how long to reuse the loaded shelf before asking again
PAGE_SIZE = 1000   # Supabase sends at most 1000 rows at a time

SHELF_COLUMNS = (
    "id, status, pages, pages_read, rating, added_on, started_on, finished_on, "
    "share_notes, books!inner(olid, title, author, cover_url, pages, year, description)"
)


def _connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _run(sql, params=(), fetch=False):
    with closing(_connect()) as conn:
        cur = conn.execute(sql, params)
        conn.commit()
        return [dict(r) for r in cur.fetchall()] if fetch else cur.lastrowid


def init_db():
    """Create the search cache if it isn't there yet."""
    with closing(_connect()) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS catalog (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                olid        TEXT UNIQUE NOT NULL,   -- "gb:<id>" or Open Library id
                title       TEXT NOT NULL,
                author      TEXT DEFAULT '',
                cover_url   TEXT DEFAULT '',
                pages       INTEGER DEFAULT 0,
                year        INTEGER,
                description TEXT                    -- NULL = not fetched yet
            )
        """)
        # A file made by an older version may not have this column
        columns = {r[1] for r in conn.execute("PRAGMA table_info(catalog)")}
        if "description" not in columns:
            conn.execute("ALTER TABLE catalog ADD COLUMN description TEXT")
        conn.commit()


# ---------- Catalog (search cache) ----------

def catalog_insert_many(books):
    """Insert books into the catalog and fill missing page counts."""
    rows = [
        (b["olid"], 
         b["title"], 
         b.get("author", ""), 
         b.get("cover_url", ""),
         b.get("pages") or 0, 
         b.get("year"),
         b.get("description") or None,
         )
        for b in books if b.get("olid")
    ]
    with closing(_connect()) as conn:
        conn.executemany(
            """
            INSERT INTO catalog
                (olid, title, author, cover_url, pages, year, description)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(olid) DO UPDATE SET
                description = COALESCE(catalog.description, excluded.description),
                pages = CASE
                    WHEN catalog.pages = 0 AND excluded.pages > 0
                    THEN excluded.pages
                    ELSE catalog.pages
                END
            """,
            rows,
        )
        conn.commit()
        return conn.total_changes


def get_description(olid):
    """None if never fetched, '' if fetched but none found."""
    rows = _run("SELECT description FROM catalog WHERE olid = ?", (olid,), fetch=True)
    return rows[0]["description"] if rows else None


def set_description(olid, description):
    _run("UPDATE catalog SET description = ? WHERE olid = ?", (description, olid))


def catalog_count():
    return _run("SELECT COUNT(*) AS n FROM catalog", fetch=True)[0]["n"]


_PUNCT = ".,:;'’!?()\"-"


def _strip_sql(expr):
    expr = f"lower({expr})"
    for ch in _PUNCT:
        escaped = ch.replace(chr(39), chr(39) * 2)
        expr = f"REPLACE({expr}, '{escaped}', '')"
    return expr


def _strip(text):
    return "".join(ch for ch in text.lower() if ch not in _PUNCT)


def search_catalog(query, limit=12):
    words = _strip(query).split()
    if not words:
        return []
    haystack = _strip_sql("title || ' ' || author")
    where = " AND ".join(f"{haystack} LIKE ?" for _ in words)
    params = [f"%{word}%" for word in words] + [" ".join(words) + "%", limit]
    return _run(
        f"""SELECT olid, title, author, cover_url, pages, year FROM catalog
            WHERE {where}
            ORDER BY ({_strip_sql("title")} LIKE ?) DESC, id
            LIMIT ?""",
        params,
        fetch=True,
    )


# ---------- Shelf (Supabase) ----------

def _table(name):
    return supa.client().table(name)


def today():
    """Today's date where the visitor is (the server may be elsewhere)."""
    try:
        return datetime.now(ZoneInfo(st.context.timezone)).date()
    except Exception:
        return date.today()


def _all_rows(query):
    """Every row of a query, page by page."""
    rows = []
    while True:
        part = query().range(len(rows), len(rows) + PAGE_SIZE - 1).execute().data
        rows += part
        if len(part) < PAGE_SIZE:
            return rows


def _book(row):
    """One user_books row (with its book) -> the book dict the site uses."""
    b = row["books"]
    return {
        "id": row["id"],
        "status": row["status"],
        "pages": row["pages"] or b["pages"] or 0,
        "pages_read": row["pages_read"] or 0,
        "rating": float(row["rating"] or 0),
        "added_on": row["added_on"],
        "started_on": row["started_on"],
        "finished_on": row["finished_on"],
        "share_notes": bool(row.get("share_notes")),
        "olid": b["olid"],
        "title": b["title"],
        "author": b["author"] or "",
        "cover_url": b["cover_url"] or "",
        "year": b["year"],
        "description": b["description"],
    }


def forget_shelf():
    """Load the shelf from Supabase again next time it's needed."""
    st.session_state.pop("shelf_books", None)


def list_books():
    """Everything on your shelves, newest first."""
    saved = st.session_state.get("shelf_books")
    if saved and time.time() - saved[0] < KEEP_SECONDS:
        return saved[1]
    rows = _all_rows(
        lambda: _table("user_books").select(SHELF_COLUMNS)
        .eq("user_id", auth.user_id())
        .order("created_at", desc=True).order("id", desc=True)
    )
    books = [_book(r) for r in rows]
    st.session_state["shelf_books"] = (time.time(), books)
    return books


def get_book(shelf_id):
    return next((b for b in list_books() if b["id"] == shelf_id), None)


def entry_for(olid):
    """Your shelf entry for a book, or None if it's not on a shelf."""
    return next((b for b in list_books() if b["olid"] == olid), None)


def _catalog_id(book):
    """The book's id in the shared books table, adding it the first time."""
    def find():
        rows = _table("books").select("id, pages").eq("olid", book["olid"]).execute().data
        return rows[0] if rows else None

    found = find()
    if found:
        return found
    try:
        return _table("books").insert({
            "olid": book["olid"],
            "title": book["title"],
            "author": book.get("author") or "",
            "cover_url": book.get("cover_url") or "",
            "pages": book.get("pages") or 0,
            "year": book.get("year"),
            "description": book.get("description") or None,
        }).execute().data[0]
    except Exception:
        found = find()  # someone else added it at the same moment
        if found:
            return found
        raise


def add_book(book, status):
    """Put a book on a shelf. Returns None if it's already on one."""
    if entry_for(book["olid"]):
        return None
    row = _catalog_id(book)
    pages = book.get("pages") or row["pages"] or 0
    day = today().isoformat()
    added = _table("user_books").insert({
        "user_id": auth.user_id(),
        "book_id": row["id"],
        "status": status,
        "pages": pages,
        "pages_read": pages if status == "Read" else 0,
        "added_on": day,
        "started_on": day if status in ("Reading", "Read") else None,
        "finished_on": day if status == "Read" else None,
    }).execute().data[0]
    forget_shelf()
    return added["id"]


def _update(shelf_id, **values):
    _table("user_books").update(values).eq("id", shelf_id).execute()
    forget_shelf()


def move_book(book, status):
    """Move a book to another shelf, with sensible dates and progress."""
    day = today().isoformat()
    pages_read, started = book["pages_read"], book["started_on"]
    if status == "Want to read":
        pages_read, started = 0, None
    elif status != "Not for me":
        started = started or day
    if status == "Read":
        pages_read = book["pages"] or pages_read
    _update(
        book["id"],
        status=status,
        pages=max(book["pages"], pages_read),
        pages_read=pages_read,
        started_on=started,
        finished_on=(book["finished_on"] or day) if status == "Read" else None,
    )
    # Finishing a book you were reading: the last pages were read today
    if book["status"] == "Reading" and status == "Read":
        log_reading(book["id"], pages_read - book["pages_read"])


def rate_book(book, rating):
    """0 = not rated, otherwise 0.5 to 5 in half steps."""
    _update(book["id"], rating=rating or 0)


def update_progress(book, page):
    """Save the page you're on, and count the pages you read today."""
    page = max(0, min(int(page), book["pages"] or 100000))
    _update(book["id"], pages=book["pages"], pages_read=page)
    log_reading(book["id"], page - book["pages_read"])


def delete_book(shelf_id):
    _table("user_books").delete().eq("id", shelf_id).execute()
    forget_shelf()


# ---------- Reading log ----------

def log_reading(shelf_id, delta):
    """Record pages read today (negative if the page number was corrected down)."""
    if delta:
        _table("reading_logs").insert({
            "user_id": auth.user_id(),
            "user_book_id": shelf_id,
            "day": today().isoformat(),
            "pages": delta,
        }).execute()


def reading_by_day():
    """{'2026-12-05': 42, ...}: pages read per day."""
    totals = {}
    for r in _all_rows(lambda: _table("reading_logs").select("day, pages").order("id")):
        totals[r["day"]] = totals.get(r["day"], 0) + r["pages"]
    return {day: max(pages, 0) for day, pages in totals.items()}


# ---------- My notes ----------

def notes_for(shelf_id):
    """Your notes for one book, in page order. Notes with no page come last."""
    return (
        _table("book_notes").select("id, body, page, created_at")
        .eq("user_book_id", shelf_id)
        .order("page", nullsfirst=False).order("created_at")
        .execute().data
    )


def add_note(shelf_id, body, page=None):
    _table("book_notes").insert(
        {"user_book_id": shelf_id, "body": body.strip(), "page": page}
    ).execute()


def edit_note(note_id, body, page=None):
    _table("book_notes").update({
        "body": body.strip(),
        "page": page,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", note_id).execute()


def delete_note(note_id):
    _table("book_notes").delete().eq("id", note_id).execute()


def note_counts():
    """{shelf id: how many notes you wrote}, for the For you tab."""
    counts = {}
    for r in _all_rows(lambda: _table("book_notes").select("user_book_id").order("id")):
        counts[r["user_book_id"]] = counts.get(r["user_book_id"], 0) + 1
    return counts


# ---------- Community ----------
# Other readers' names and ids never leave the database: these functions
# only return the words, the page or stars, and nothing about who wrote them.

def _call(name, **params):
    return supa.client().rpc(name, params).execute().data


def set_share_notes(shelf_id, on):
    _update(shelf_id, share_notes=on)


def readers_notes(shelf_id):
    return _call("readers_notes", p_user_book_id=shelf_id)


def report_note(note_id):
    _call("report_note", p_note_id=note_id)


def readers_comments(shelf_id):
    return _call("book_comments_for", p_user_book_id=shelf_id)


def my_comment(shelf_id):
    rows = (
        _table("book_comments").select("id, body, spoiler")
        .eq("user_book_id", shelf_id).execute().data
    )
    return rows[0] if rows else None


def save_comment(shelf_id, existing, body, spoiler):
    values = {"body": body.strip(), "spoiler": spoiler}
    if existing:
        values["updated_at"] = datetime.now(timezone.utc).isoformat()
        _table("book_comments").update(values).eq("id", existing["id"]).execute()
    else:
        _table("book_comments").insert({"user_book_id": shelf_id, **values}).execute()


def delete_comment(comment_id):
    _table("book_comments").delete().eq("id", comment_id).execute()


def report_comment(comment_id):
    _call("report_comment", p_comment_id=comment_id)


def mark_spoiler(comment_id):
    _call("mark_spoiler", p_comment_id=comment_id)


def hide_reader(note_id=None, comment_id=None):
    """Hide everything from the writer of a note or comment, for you only."""
    if note_id is not None:
        _call("hide_reader", p_note_id=note_id)
    else:
        _call("hide_reader", p_comment_id=comment_id)


# ---------- Profile ----------

def profile():
    """Your name, photo and theme."""
    if "profile" not in st.session_state:
        rows = _table("profiles").select("*").eq("id", auth.user_id()).execute().data
        st.session_state["profile"] = rows[0] if rows else {}
    return st.session_state["profile"]


def save_profile(**values):
    rows = _table("profiles").update(values).eq("id", auth.user_id()).execute().data
    if rows:
        st.session_state["profile"] = rows[0]
