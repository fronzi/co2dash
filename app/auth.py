"""
Optional sign-in gate for a hosted instance.

Three modes, decided by the deployment, never by the visitor:

  open        no `[auth]` section in secrets. Local use and demos. Everyone who
              can reach the URL can use the app.
  private     `[auth]` (an OpenID Connect provider) AND `[access]
              allowed_emails`. A visitor must sign in, and the verified e-mail
              must be on the list. Fails closed: no list, or an empty one,
              admits nobody.
  refused     CO2DASH_REQUIRE_AUTH=1 is set but `[auth]` is missing. The app
              shows an operator message and serves nothing, so a
              misconfigured private deployment cannot come up open.

What this does NOT do: it does not separate one signed-in user's session data
from another's beyond Streamlit's own per-session state (nothing is stored
server-side, so there is nothing shared to leak), and it does not log access.
Secrets live in `.streamlit/secrets.toml` or the host's secret store, never in
the repository. See `.streamlit/secrets.toml.example`.
"""
from __future__ import annotations

import os
from typing import Iterable, Optional

import streamlit as st


def email_allowed(email: Optional[str], allow_list: Iterable[str]) -> bool:
    """True if `email` matches an entry: a full address, or `@domain` for a
    whole domain. Case-insensitive. Empty list or empty e-mail -> False."""
    if not email or "@" not in email:
        return False
    e = email.strip().lower()
    for entry in allow_list or ():
        entry = str(entry).strip().lower()
        if not entry:
            continue
        if entry.startswith("@"):
            if e.endswith(entry):
                return True
        elif e == entry:
            return True
    return False


def _secrets_section(name: str):
    try:
        return st.secrets[name] if name in st.secrets else None
    except Exception:           # no secrets file at all
        return None


def auth_configured() -> bool:
    return _secrets_section("auth") is not None


def auth_required_by_env() -> bool:
    return os.environ.get("CO2DASH_REQUIRE_AUTH", "").strip().lower() in ("1", "true", "yes")


def require_login() -> Optional[str]:
    """Gate the app. Returns the signed-in e-mail in private mode, None in open
    mode. In every other case it draws a message and stops the script."""
    if not auth_configured():
        if auth_required_by_env():
            st.error("**This instance is not available.** It is set to require "
                     "sign-in (CO2DASH_REQUIRE_AUTH) but no identity provider "
                     "is configured. Operator: add an `[auth]` section to the "
                     "secrets; see `.streamlit/secrets.toml.example`.",
                     icon=":material/lock:")
            st.stop()
        return None

    # .get, not attribute access: a missing flag must mean "not signed in"
    if not st.user.get("is_logged_in", False):
        st.title("co2dash")
        st.write("Decision support for CO₂-utilisation research. This is a "
                 "private instance: sign in with an invited account.")
        if st.button("Sign in", type="primary", icon=":material/login:"):
            st.login()
        st.stop()

    email = st.user.get("email")
    access = _secrets_section("access")
    allow = list(access.get("allowed_emails", [])) if access is not None else []
    # Some providers mark unverified addresses; an unverified one proves nothing.
    verified = st.user.get("email_verified", True) is not False
    if not (verified and email_allowed(email, allow)):
        st.title("co2dash")
        st.error(f"**{email or 'This account'} is not invited to this "
                 f"instance.** Ask the person who sent you the link to add "
                 f"your address, or sign in with the invited one.",
                 icon=":material/block:")
        if st.button("Sign out", icon=":material/logout:"):
            st.logout()
        st.stop()
    return email


def account_box(email: Optional[str]) -> None:
    """Sidebar footer showing who is signed in, with a sign-out button."""
    if email is None:
        return
    with st.sidebar:
        st.divider()
        st.caption(f"Signed in as {email}")
        if st.button("Sign out", icon=":material/logout:", key="logout_btn"):
            st.logout()
