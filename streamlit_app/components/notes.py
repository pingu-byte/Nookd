"""My notes on the book page: as many as you like, each with an optional page."""

import streamlit as st

from components.common import plain
from services import db
from services.i18n import t

MAX_CHARS = 500


def _set(key, value):
    st.session_state[key] = value


def _delete(note, book, where):
    db.delete_note(note["id"])
    # No "are you sure?": it's gone right away, with Undo next to the message
    st.session_state[f"undo_note_{where}"] = (book["id"], note["body"], note["page"])


def _undo(where):
    shelf_id, body, page = st.session_state.pop(f"undo_note_{where}")
    db.add_note(shelf_id, body, page)


def _fields(body="", page=None):
    text = st.text_area(
        t("Note"), value=body, max_chars=MAX_CHARS, height=100,
        placeholder=t("Passages That Stayed With Me"), label_visibility="collapsed",
    )
    c1, c2, c3 = st.columns([2, 2, 2], vertical_alignment="bottom")
    number = c1.number_input(t("Page"), min_value=1, value=page, step=1,
                             placeholder=t("Page"), label_visibility="collapsed")
    return text, number, c2, c3


def notes_section(book, where):
    notes = db.notes_for(book["id"])
    with st.container(border=True, key=f"notes_{where}"):
        count = f' <span class="meta">{len(notes)}</span>' if notes else ""
        st.markdown(f'<div class="card-head">❝ {t("My notes")}{count}</div>', unsafe_allow_html=True)

        with st.form(f"note_new_{where}_{book['id']}", border=False, clear_on_submit=True):
            body, page, _, right = _fields()
            added = right.form_submit_button(t("Add note"), use_container_width=True)
        if added and body.strip():
            db.add_note(book["id"], body, page)
            st.rerun()

        undo = st.session_state.get(f"undo_note_{where}")
        if undo and undo[0] == book["id"]:
            with st.container(horizontal=True, vertical_alignment="center", key=f"undo_{where}"):
                st.caption(t("Note deleted."))
                st.button(t("Undo"), key=f"undo_btn_{where}", type="tertiary",
                          on_click=_undo, args=(where,))

        editing_key = f"note_editing_{where}"
        for note in notes:
            if st.session_state.get(editing_key) == note["id"]:
                with st.form(f"note_edit_{where}_{note['id']}"):
                    body, page, left, right = _fields(note["body"], note["page"])
                    cancel = left.form_submit_button(t("Cancel"), use_container_width=True)
                    save = right.form_submit_button(t("Save"), use_container_width=True)
                if save and body.strip():
                    db.edit_note(note["id"], body, page)
                if cancel or (save and body.strip()):
                    st.session_state.pop(editing_key)
                    st.rerun()
                continue

            meta = " · ".join(filter(None, [
                f'p. {note["page"]}' if note["page"] else "",
                note["created_at"][:10].replace("-", "."),
            ]))
            c1, c2 = st.columns([12, 1])
            c1.markdown(
                f'<div class="note"><div class="note-body">{plain(note["body"])}</div>'
                f'<div class="meta">{meta}</div></div>',
                unsafe_allow_html=True,
            )
            with c2.popover("⋮", key=f"notemenu_{where}_{note['id']}"):
                st.button(t("Edit"), key=f"note_e_{where}_{note['id']}", on_click=_set,
                          args=(editing_key, note["id"]), use_container_width=True)
                st.button(t("Delete"), key=f"note_d_{where}_{note['id']}", on_click=_delete,
                          args=(note, book, where), use_container_width=True)
