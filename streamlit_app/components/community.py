"""Community, for books you've started: Readers' notes and Share your thoughts.

No names, likes or replies. The database only sends the words (see the
functions in flutter_steps/step34_community/community.sql).
"""

import re

import streamlit as st

from components.common import plain, stars
from services import db
from services.i18n import t

SHELVES = ("Reading", "Read", "Not for me")
FIRST_SHOWN = 10
MAX_CHARS = 500

# Words that often give the story away. Not a block, just a nudge.
SPOILER_WORDS = re.compile(
    r"\b(ending|ended|ends|the end|dies|died|death|dead|kill(s|ed|er)?|murder(er|ed)?|"
    r"twist|turns out|reveal(s|ed)?|epilogue|last (chapter|page)|final (chapter|page)|"
    r"in the end|betray(s|ed)?)\b",
    re.I,
)


def might_spoil(text):
    return bool(SPOILER_WORDS.search(text))


def _open(where, view):
    st.session_state[f"community_{where}"] = view


def _act(action, args, message):
    """Report, hide or mark a spoiler. Runs before the page is drawn again."""
    action(*args)
    st.session_state["flash"] = t(message)


def open_view(where):
    """'notes', 'thoughts' or None."""
    return st.session_state.get(f"community_{where}")


def close_view(where):
    st.session_state.pop(f"community_{where}", None)


def community_card(where):
    with st.container(border=True, key=f"community_{where}_card"):
        st.markdown(
            f'<div class="card-head">{t("Community")}</div>'
            f'<div class="meta">{t("Quiet thoughts from other readers, by page")}</div>',
            unsafe_allow_html=True,
        )
        with st.container(horizontal=True, key=f"community_{where}_btns"):
            st.button(t("Readers' notes"), key=f"go_notes_{where}", icon=":material/auto_stories:",
                      on_click=_open, args=(where, "notes"))
            st.button(t("Share your thoughts"), key=f"go_thoughts_{where}",
                      icon=":material/chat_bubble:", on_click=_open, args=(where, "thoughts"))


def community_view(book, where):
    """The page that opened from the card, in place of the book page."""
    st.button(t("← Back to the book"), key=f"community_back_{where}",
              on_click=close_view, args=(where,))
    if open_view(where) == "notes":
        _readers_notes(book, where)
    else:
        _thoughts(book, where)


def _head(title, book, subtitle):
    st.subheader(title)
    st.markdown(f'<div class="card-title">{plain(book["title"])}</div>'
                f'<div class="meta">{subtitle}</div>', unsafe_allow_html=True)


# ---------- Readers' notes ----------

def _share_changed(book, key):
    on = st.session_state[key]
    db.set_share_notes(book["id"], on)
    st.session_state["flash"] = t(
        "Your notes for this book are shared without your name." if on
        else "Your notes for this book are private again."
    )


def _readers_notes(book, where):
    _head(t("Readers' notes"), book, t("Quiet thoughts from other readers, by page"))
    with st.container(border=True, key=f"share_{where}"):
        key = f"share_toggle_{where}_{book['id']}"
        st.toggle(t("Share my notes anonymously"), value=book["share_notes"], key=key,
                  on_change=_share_changed, args=(book, key))
        st.caption(t(
            "Your notes for this book appear here without your name. Readers still reading only "
            "see notes up to their page. Turn off any time." if book["share_notes"] else
            "Your notes for this book are private. Turn this on to share them here without your name."
        ))

    reading = book["status"] == "Reading"
    if reading:
        st.caption("🔒 " + t("Showing notes up to page {page}, so nothing gets spoiled.",
                            page=book["pages_read"]))
    notes = db.readers_notes(book["id"])
    if not notes:
        st.info(t("No shared notes up to your page yet." if reading
                  else "No shared notes for this book yet."))
        return
    everything = st.session_state.get(f"all_notes_{where}", False)
    for note in notes if everything else notes[:FIRST_SHOWN]:
        c1, c2 = st.columns([12, 1])
        page = f'<div class="meta">p. {note["page"]}</div>' if note["page"] else ""
        c1.markdown(f'<div class="note theirs"><div class="note-body">{plain(note["body"])}</div>{page}</div>',
                    unsafe_allow_html=True)
        with c2.popover("⋮", key=f"notemenu_{where}_r{note['id']}"):
            st.button(t("Report"), key=f"rn_report_{where}_{note['id']}", use_container_width=True,
                      on_click=_act, args=(db.report_note, (note["id"],),
                                           "Thanks for reporting. This note is hidden."))
            st.button(t("Hide this reader"), key=f"rn_hide_{where}_{note['id']}", use_container_width=True,
                      on_click=_act, args=(db.hide_reader, (note["id"], None),
                                           "You won't see anything from this reader again."))
    if len(notes) > FIRST_SHOWN:
        st.toggle(t("Show all {n} notes", n=len(notes)), key=f"all_notes_{where}")


# ---------- Share your thoughts ----------

def _tag(rating, reading):
    """Stars, a "Reading" tag for someone still reading, or nothing."""
    if reading:
        return f'<span class="tag">📖 {t("Reading")}</span>'
    return stars(rating) if rating else ""


def _delete_mine(comment_id):
    db.delete_comment(comment_id)
    st.session_state["flash"] = t("Your thoughts were removed.")


def _set(key, value):
    st.session_state[key] = value


def _thoughts(book, where):
    _head(t("Share your thoughts"), book, t("No names, no likes, no replies. Just thoughts."))
    mine = db.my_comment(book["id"])
    editing = f"thoughts_edit_{where}"
    reading = book["status"] == "Reading"
    my_tag = _tag(book["rating"], reading)

    with st.container(border=True, key=f"mine_{where}"):
        st.markdown(f'<div class="card-head">{t("Your thoughts")} {my_tag}</div>', unsafe_allow_html=True)
        if mine and not st.session_state.get(editing):
            st.markdown(plain(mine["body"]), unsafe_allow_html=True)
            if mine["spoiler"]:
                st.caption(t("Marked as containing spoilers"))
            with st.container(horizontal=True, key=f"mine_btns_{where}"):
                st.button(t("Edit"), key=f"mine_edit_{where}", on_click=_set, args=(editing, True))
                st.button(t("Delete"), key=f"mine_delete_{where}", on_click=_delete_mine, args=(mine["id"],))
        else:
            _composer(book, where, mine, editing, reading)

    comments = db.readers_comments(book["id"])
    if not comments:
        st.info(t("No one has shared their thoughts on this book yet."))
    for c in comments:
        _comment(c, where)


def _composer(book, where, mine, editing, reading):
    nudge = f"nudge_{where}"
    with st.form(f"thoughts_form_{where}_{book['id']}", border=False):
        body = st.text_area(
            t("Your thoughts"), value=mine["body"] if mine else "", max_chars=MAX_CHARS, height=120,
            placeholder=t("How is it going so far?" if reading else "What did you think of this book?"),
            label_visibility="collapsed",
        )
        spoiler = st.checkbox(t("Contains spoilers"), value=bool(mine and mine["spoiler"]))
        c1, c2, c3 = st.columns(3)
        post = c1.form_submit_button(t("Save" if mine else "Post"), use_container_width=True)
        anyway = st.session_state.get(nudge) and c2.form_submit_button(
            t("Post as is"), use_container_width=True)
        cancel = mine and c3.form_submit_button(t("Cancel"), use_container_width=True)

    if cancel:
        st.session_state.pop(editing, None)
        st.session_state.pop(nudge, None)
        st.rerun()
    if (post or anyway) and body.strip():
        if post and not spoiler and might_spoil(body) and not st.session_state.get(nudge):
            st.session_state[nudge] = True  # ask once, gently
            st.rerun()
        if anyway or spoiler or not might_spoil(body):
            db.save_comment(book["id"], mine, body, spoiler)
            st.session_state.pop(editing, None)
            st.session_state.pop(nudge, None)
            st.session_state["flash"] = t("Thanks for sharing your thoughts.")
            st.rerun()
    if st.session_state.get(nudge):
        st.info(t("This might give part of the story away. Tick “Contains spoilers” so it's hidden "
                  "until someone taps it, or choose Post as is."))


def _comment(c, where):
    shown = f"spoiler_shown_{where}_{c['id']}"
    c1, c2 = st.columns([12, 1])
    with c1.container(border=True, key=f"comment_{where}_{c['id']}"):
        tag = _tag(float(c["rating"] or 0), c["reading"])
        if tag:
            st.markdown(tag, unsafe_allow_html=True)
        if c["spoiler"] and not st.session_state.get(shown):
            st.button(t("Spoiler, tap to show"), key=f"spoiler_{where}_{c['id']}",
                      icon=":material/visibility_off:", on_click=_set, args=(shown, True))
        else:
            st.markdown(plain(c["body"]), unsafe_allow_html=True)
    with c2.popover("⋮", key=f"notemenu_{where}_c{c['id']}"):
        if not c["spoiler"]:
            st.button(t("Mark as spoiler"), key=f"c_spoil_{where}_{c['id']}", use_container_width=True,
                      on_click=_act, args=(db.mark_spoiler, (c["id"],), "Marked as a spoiler."))
        st.button(t("Report"), key=f"c_report_{where}_{c['id']}", use_container_width=True,
                  on_click=_act, args=(db.report_comment, (c["id"],),
                                       "Thanks for reporting. This comment is hidden."))
        st.button(t("Hide this reader"), key=f"c_hide_{where}_{c['id']}", use_container_width=True,
                  on_click=_act, args=(db.hide_reader, (None, c["id"]),
                                       "You won't see anything from this reader again."))
