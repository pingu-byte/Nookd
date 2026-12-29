import html
from st_keyup import st_keyup
from pathlib import Path
from PIL import Image
import base64

import streamlit as st

from config import APP_NAME

from components.splash import show_splash
from components.dashboard import dashboard
from components.book_card import book_card
from components.auth_page import auth_page
from components.book_page import book_page, close_book, open_book
from components.search_dropdown import search_dropdown
from components.common import ICONS, cover
from components.community import close_view
from components.feed import recs_tab
from components.favicon import set_favicon
from components.nearby import nearby_tab
from components.profile import profile_tab
from components.progress import progress
from components.session_cookie import clear_session_cookie, save_session_cookie
from components.store_links import store_links

from services import auth, db
from services.book_search import search_books, deep_search
from services.i18n import KOREAN_ENABLED, LANGUAGES, t


# -----------------------------------
# 1. SETUP
# -----------------------------------

BASE_DIR = Path(__file__).parent

st.set_page_config(
    page_title=APP_NAME,
    page_icon=Image.open(BASE_DIR / "assets" / "images" / "talenook" / "iconOnly_transparent.png"),
    layout="wide",
)

EMPTY = {
    "Want to read": "Nothing here yet. Use the Search tab to find your next book.",
    "Reading": "You're not reading anything right now.",
    "Read": "Finished books will show up here.",
    "Not for me": "Books you decided aren't for you will show up here.",
}


def load_css():
    css = (BASE_DIR / "assets" / "styles.css").read_text(encoding="utf-8")

    if st.session_state.get("dark_mode"):
        css += (BASE_DIR / "assets" / "dark.css").read_text(encoding="utf-8")

    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


load_css()
set_favicon()
show_splash()
db.init_db()

# Signing out of a Google account: our cookie goes first, then Streamlit's
if st.session_state.get("google_logout"):
    if clear_session_cookie():
        st.session_state.pop("google_logout")
        st.logout()
    st.stop()

signed_in = auth.start()
save_session_cookie()
if not signed_in:
    auth_page()
    st.stop()

# Load your shelf and profile first, so a connection problem shows one clear message
try:
    db.list_books()
    db.profile()
except Exception as error:
    print(f"Could not reach Supabase: {error!r}")
    st.error("Could not load your bookshelf. Check your connection and refresh the page.")
    st.stop()

# Your saved theme, once per visit
if "theme_loaded" not in st.session_state:
    st.session_state["theme_loaded"] = True
    dark = db.profile().get("theme") == "dark"
    if dark != bool(st.session_state.get("dark_mode")):
        st.session_state["dark_mode"] = dark
        st.rerun()

if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"))


# -----------------------------------
# 2. BOOKSHELF
# -----------------------------------

def open_shelf(status):
    st.session_state["open_shelf"] = status


def close_shelf():
    st.session_state["open_shelf"] = None


def shelf_stack(items):
    """Overlapping cover thumbnails, like Goodreads."""
    covers = ""
    for i, b in enumerate(items[:3]):
        if b.get("cover_url"):
            covers += f'<img src="{html.escape(b["cover_url"])}" style="--i:{i}">'
        else:
            covers += f'<div class="stack-ph" style="--i:{i}">📖</div>'
    if not covers:
        covers = '<div class="stack-empty">＋</div>'
    return f'<div class="stack">{covers}</div>'


def reading_card(book):
    with st.container(border=True, key=f"bookcard_{book['id']}"):
        head = st.container(key=f"bookhead_r{book['id']}")
        head.button(" ", key=f"bookbtn_r{book['id']}", on_click=open_book, args=(book,))
        c1, c2 = head.columns([1, 3])

        with c1:
            cover(book["cover_url"])

        with c2:
            st.markdown(
                f'<div class="card-title">{html.escape(book["title"])}</div>'
                f'<div class="meta">{html.escape(book["author"] or t("Unknown author"))}</div>',
                unsafe_allow_html=True,
            )
        progress(book, "home")


def add_from_search(book, status, slug):
    st.session_state[f"full_{slug}"] = False
    db.add_book(book, status)
    counter = f"shelfadd_n_{slug}"
    st.session_state[counter] = st.session_state.get(counter, 0) + 1
    st.session_state["flash"] = t(
        "Added “{title}” to {shelf}", title=book["title"], shelf=t(status)
    )


def add_to_shelf(status, owned):
    slug = status.lower().replace(" ", "_")
    n = st.session_state.get(f"shelfadd_n_{slug}", 0)

    full_key = f"full_{slug}"
    term = st_keyup(
        "Add a book",
        placeholder=t("🔍 Add a book to {shelf}", shelf=t(status)),
        key=f"shelfadd_{slug}_{n}",
        debounce=350,
        label_visibility="collapsed",
        on_change=set_flag,
        args=(full_key, False),
        on_submit=set_flag,
        submit_args=(full_key, True),
    ).strip()
    if len(term) < 2:
        return

    full = st.session_state.get(full_key, False)
    try:
        with st.spinner(t("Searching...")):
            results = find_books(term, full)
    except Exception as e:
        st.caption(f"⚠️ Search error: {e}")
        return

    if not results:
        st.caption(t("No books found. Try another title or author."))
        return

    if full:
        st.caption(t("All results for “{term}” ({n})", term=term, n=len(results)))

    search_dropdown(
        results if full else results[:8], owned,
        f"full_shelf_{slug}" if full else f"shelf_{slug}",
        on_pick=add_from_search, extra_args=(status, slug),
        action=t("＋ Add"), owned_clickable=False,
    )
    if not full:
        st.caption(t("Can't find it? Press Enter to see all results."))

def book_grid(items):
    for i in range(0, len(items), 2):
        cols = st.columns(2)
        for col, book in zip(cols, items[i:i + 2]):
            with col:
                book_card(book)


def shelf_tab():
    books = db.list_books()
    current = st.session_state.get("open_shelf")

    if st.session_state.get("open_book"):
        book_page(st.session_state["open_book"], close_book, "shelf")
        return

    # ---- A single shelf is open ----
    if current:
        st.button(t("← All shelves"), key="back_btn", on_click=close_shelf)
        st.subheader(f"{ICONS[current]} {t(current)}")
        add_to_shelf(current, {b["olid"] for b in books})

        items = [b for b in books if b["status"] == current]
        if not items:
            empty = EMPTY[current]
            if isinstance(empty, tuple):
                empty = f"{empty[1]}. {empty[2]}"
            st.info(t(empty))
        else:
            book_grid(items)
        return

    # ---- Overview ----
    query = st_keyup(
        "Search your shelves",
        placeholder=t("🔍  Search books on your shelves"),
        key="shelf_search",
        debounce=250,
        label_visibility="collapsed",
    ).strip().lower()
   
    if query:
        matches = [
            b for b in books
            if query in b["title"].lower()
            or query in (b["author"] or "").lower()
        ]
        if matches:
            search_dropdown(
                matches, set(), "myshelf", on_pick=open_book,
                right_label=lambda b: f"{ICONS[b['status']]} {t(b['status'])}",
            )
        else:
            st.caption(t("No books on your shelves match that."))

    reading = [b for b in books if b["status"] == "Reading"]

    if reading:
        st.markdown(
            f'<div class="section-label">{t("Currently reading")}</div>',
            unsafe_allow_html=True,
        )
        for i in range(0, len(reading), 2):
            cols = st.columns(2)
            for col, book in zip(cols, reading[i:i + 2]):
                with col:
                    reading_card(book)

    st.markdown(
        f'<div class="section-label">{t("Shelves")}</div>',
        unsafe_allow_html=True,
    )

    for status in db.STATUSES:
        items = [b for b in books if b["status"] == status]
        n = len(items)
        slug = status.lower().replace(" ", "_")

        if status != db.STATUSES[0]:
            st.markdown('<div class="shelf-sep"></div>', unsafe_allow_html=True)

        with st.container(key=f"shelfrow_{slug}"):
            st.markdown(
                '<div class="shelf-row">'
                f"{shelf_stack(items)}"
                '<div class="shelf-info">'
                f'<div class="shelf-name">{ICONS[status]} {t(status)}</div>'
                f'<div class="shelf-count">{t("{n} books" if n != 1 else "{n} book", n=n)}</div>'
                "</div>"
                '<div class="shelf-chev">›</div>'
                "</div>",
                unsafe_allow_html=True,
            )
            st.button(
                " ",
                key=f"open_{slug}",
                on_click=open_shelf,
                args=(status,),
            )

# -----------------------------------
# 3. SEARCH
# -----------------------------------

@st.cache_data(ttl=600, show_spinner=False)
def _cached_search(term):
    results = search_books(term)
    if not results:
        raise LookupError  # don't remember "nothing found"
    return results


@st.cache_data(ttl=600, show_spinner=False)
def _cached_deep_search(term):
    results = deep_search(term)
    if not results:
        raise LookupError
    return results


def find_books(term, full):
    try:
        return _cached_deep_search(term) if full else _cached_search(term)
    except LookupError:
        return []


def set_flag(name, value):
    st.session_state[name] = value


def pick_book(book):
    close_view("search")
    st.session_state["selected_book"] = book

def close_preview():
    st.session_state.pop("selected_book", None)

def new_search():
    close_preview()
    st.session_state["full_search"] = False

def search_tab():
    owned = {b["olid"] for b in db.list_books()}

    term = st_keyup(
        "Search books",
        placeholder=t("🔍  Search by title or author"),
        key="search_term",
        debounce=350,
        label_visibility="collapsed",
        on_change=new_search,
        on_submit=set_flag,
        submit_args=("full_search", True),
    ).strip()

    selected = st.session_state.get("selected_book")
    if selected:
        book_page(selected, close_preview, "search", t("← Back to results"))
        return

    if len(term) < 3:
        st.caption(t("Start typing a title or author (3+ letters)"))
        return

    full = st.session_state.get("full_search", False)
    with st.spinner(t("Searching...")):
        try:
            results = find_books(term, full)
        except Exception as e:
            st.caption(f"⚠️ Search error: {e}")
            return

    if not results:
        st.info(t("No books found. Try another title or author."))
        return

    if full:
        st.caption(t("All results for “{term}” ({n})", term=term, n=len(results)))
        search_dropdown(results, owned, "full_search", on_pick=pick_book)
    else:
        search_dropdown(results, owned, "search", on_pick=pick_book)
        st.caption(t("Can't find it? Press Enter to see all results."))

@st.cache_data
def icon_uri(filename):
    data = base64.b64encode((BASE_DIR / "assets" / "images" / filename).read_bytes()).decode()
    return f"data:image/png;base64,{data}"

# -----------------------------------
# 4. MAIN PAGE
# -----------------------------------

def save_theme():
    db.save_profile(theme="dark" if st.session_state["dark_mode"] else "light")


with st.popover("", icon=":material/settings:", key="theme_btn"):
    st.markdown(f"**{t('Settings')}**")
    if KOREAN_ENABLED:
        st.radio(
            t("Language"),
            list(LANGUAGES),
            format_func=LANGUAGES.get,
            key="lang",
            horizontal=True,
        )
    st.toggle(t("Dark mode"), key="dark_mode", on_change=save_theme)
    st.button(t("Sign out"), key="settings_sign_out", icon=":material/logout:", on_click=auth.sign_out)

def go_home():
    for k in ("open_book", "open_shelf", "selected_book", "feed_open"):
        st.session_state.pop(k, None)
    st.session_state["main_tabs"] = t("📚 My Bookshelf")


with st.container(key="home_title"):
    st.button(" ", key="home_btn", on_click=go_home)
    st.markdown(
        f'<div class="app-title">'
        f'<img class="app-logo" src="{icon_uri("talenook/iconOnly_transparent.png")}" alt="" '
        f'style="height:1em; width:auto;">'
        f"{APP_NAME}</div>",
        unsafe_allow_html=True,
    )

st.markdown(
    '<div class="app-subtitle">'
    + t("Track what you want to read, what you're reading, and what you've finished.")
    + "</div>",
    unsafe_allow_html=True,
)

store_links()

tab_shelf, tab_search, tab_recs, tab_nearby, tab_dash, tab_profile = st.tabs([
    t("📚 My Bookshelf"),
    t("🔎 Search books"),
    t("✨ For you"),
    t("📍 Nearby"),
    t("📊 Dashboard"),
    t("👤 Profile"),
], key="main_tabs", on_change="rerun")

with tab_shelf:
    shelf_tab()

with tab_search:
    search_tab()

# These load only when you open them
if tab_recs.open:
    with tab_recs:
        recs_tab()

if tab_nearby.open:
    with tab_nearby:
        nearby_tab()

if tab_dash.open:
    with tab_dash:
        dashboard(db.list_books(), db.reading_by_day())

if tab_profile.open:
    with tab_profile:
        profile_tab()
