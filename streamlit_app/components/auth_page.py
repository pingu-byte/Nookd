"""The first page: sign in or create an account."""

import streamlit as st

from components.splash import logo_uri
from components.store_links import store_links
from config import TAGLINE
from services import auth, supa


def _switch():
    st.session_state["creating"] = not st.session_state.get("creating", False)


def _submit(creating, email, password):
    email = email.strip()
    if "@" not in email:
        st.error("Enter a valid email address.")
        return
    if len(password) < 6:
        st.error("Use at least 6 characters.")
        return
    try:
        with st.spinner("One moment..."):
            if not creating:
                auth.sign_in(email, password)
            elif not auth.sign_up(email, password):
                st.session_state["creating"] = False
                st.session_state["auth_message"] = (
                    "Check your email to confirm your account, then sign in."
                )
    except Exception as error:
        st.error("Can't connect right now. Try again in a moment."
                 if auth.is_offline(error) else str(error))
        return
    st.rerun()


def auth_page():
    with st.container(key="auth"):
        creating = st.session_state.get("creating", False)
        st.markdown(
            f'<img class="auth-logo" src="{logo_uri()}" alt="Nookd">'
            f'<div class="auth-title">{"Create your account" if creating else "Welcome to Nookd"}</div>'
            f'<div class="auth-sub">{TAGLINE}</div>',
            unsafe_allow_html=True,
        )
        if not supa.configured():
            st.error("Sign-in isn't set up yet: SUPABASE_URL and "
                     "SUPABASE_PUBLISHABLE_KEY are missing from the secrets.")
            return
        message = st.session_state.pop("auth_message", None)
        if message:
            st.info(message)

        with st.form("auth_form", border=False):
            email = st.text_input("Email", autocomplete="email")
            password = st.text_input(
                "Password", type="password",
                autocomplete="new-password" if creating else "current-password",
            )
            sent = st.form_submit_button(
                "Create account" if creating else "Sign in", use_container_width=True,
            )
        if sent:
            _submit(creating, email, password)

        if auth.google_ready():
            st.button("Continue with Google", key="google_btn", on_click=st.login,
                      icon=":material/login:", use_container_width=True)
        st.button(
            "Already have an account? Sign in" if creating else "New here? Create an account",
            key="auth_switch", type="tertiary", on_click=_switch, use_container_width=True,
        )
        st.caption("It's the same account as in the Nookd app, so your shelves match on both.")
        store_links()
