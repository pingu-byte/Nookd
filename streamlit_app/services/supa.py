"""The Supabase connection, one per visitor.

The website uses the same Supabase project as the phone app, so the same
account shows the same shelves on both. Each visitor gets their own client,
kept in st.session_state. Never put a client in st.cache_* or a global: those
are shared by everyone on the site.

Row Level Security in the database makes sure a client only ever sees the
rows of the person who signed in with it.
"""

import os

import streamlit as st
from supabase import ClientOptions, create_client


def setting(name):
    """A value from .streamlit/secrets.toml, or an environment variable."""
    try:
        value = st.secrets.get(name, "")
    except Exception:  # no secrets.toml
        value = ""
    return value or os.environ.get(name, "")


def configured():
    return bool(setting("SUPABASE_URL") and setting("SUPABASE_PUBLISHABLE_KEY"))


def client():
    """This visitor's own Supabase client."""
    if "supabase" not in st.session_state:
        st.session_state["supabase"] = create_client(
            setting("SUPABASE_URL"),
            setting("SUPABASE_PUBLISHABLE_KEY"),
            options=ClientOptions(
                # services/auth.py refreshes the session itself, so no
                # background timers are left running for each visitor.
                auto_refresh_token=False,
                persist_session=False,
                postgrest_client_timeout=20,
                function_client_timeout=30,
            ),
        )
    return st.session_state["supabase"]
