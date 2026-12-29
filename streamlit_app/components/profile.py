"""Profile: your photo, name and email, signing out, and deleting the account."""

import html

import streamlit as st

from services import auth, db
from services.i18n import t


@st.dialog("Delete your account?")
def _confirm_delete():
    st.write(t("This permanently deletes your account, shelves, ratings and notes, "
               "on this website and in the app. It cannot be undone."))
    sure = st.text_input(t("Type DELETE to confirm"), key="delete_word")
    if st.button(t("Delete account"), key="delete_final", disabled=sure.strip() != "DELETE"):
        try:
            auth.delete_account()
        except Exception as error:
            st.error(t("Could not delete your account: {error}", error=error))
            return
        st.session_state["auth_message"] = t("Your account was deleted.")
        st.rerun()


def profile_tab():
    profile = db.profile()
    name = profile.get("display_name") or t("Reader")
    photo = profile.get("avatar_url") or ""
    face = (f'<img src="{html.escape(photo)}" alt="" referrerpolicy="no-referrer">'
            if photo.startswith("https://") else html.escape(name[0].upper()))
    with st.container(key="profile"):
        st.markdown(
            f'<div class="avatar">{face}</div><div class="auth-title">{html.escape(name)}</div>'
            f'<div class="auth-sub">{html.escape(auth.user()["email"])}</div>',
            unsafe_allow_html=True,
        )
        with st.form("profile_form"):
            new_name = st.text_input(t("Name"), value=profile.get("display_name") or "", max_chars=60)
            if st.form_submit_button(t("Save")) and new_name.strip():
                db.save_profile(display_name=new_name.strip())
                st.session_state["flash"] = t("Saved.")
                st.rerun()
        st.button(t("Sign out"), key="profile_sign_out", icon=":material/logout:", on_click=auth.sign_out)
        st.button(t("Delete account"), key="profile_delete", icon=":material/delete:",
                  type="tertiary", on_click=_confirm_delete)
