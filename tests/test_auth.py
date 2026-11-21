"""Sign-in gate: the allow-list rule, and that a configured instance serves
nothing to a visitor who is not signed in. The OIDC round trip itself (a real
identity provider) is NOT tested here."""
import os
import sys

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest          # noqa: E402

from conftest import REPO_ROOT                    # noqa: E402

sys.path.insert(0, os.path.join(REPO_ROOT, "app"))
from auth import email_allowed                    # noqa: E402

APP = os.path.join(REPO_ROOT, "app", "streamlit_app.py")


@pytest.mark.parametrize("email, allow, ok", [
    ("a@x.org", ["a@x.org"], True),
    ("A@X.org ", ["a@x.org"], True),
    ("b@x.org", ["a@x.org"], False),
    ("b@x.org", ["@x.org"], True),
    ("b@evil-x.org", ["@x.org"], False),
    ("b@x.org.evil.com", ["@x.org"], False),
    ("a@x.org", [], False),
    ("a@x.org", [""], False),
    (None, ["@x.org"], False),
    ("not-an-email", ["not-an-email"], False),
])
def test_allow_list(email, allow, ok):
    assert email_allowed(email, allow) is ok


def test_open_mode_serves_the_app(monkeypatch):
    monkeypatch.delenv("CO2DASH_REQUIRE_AUTH", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and "ctx" in at.session_state


def test_required_but_unconfigured_refuses_to_serve(monkeypatch):
    monkeypatch.setenv("CO2DASH_REQUIRE_AUTH", "1")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert "ctx" not in at.session_state
    assert any("not available" in e.value for e in at.error)


def test_configured_instance_shows_only_the_sign_in_screen(monkeypatch):
    monkeypatch.delenv("CO2DASH_REQUIRE_AUTH", raising=False)
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["auth"] = {"redirect_uri": "http://localhost:8501/oauth2callback",
                          "cookie_secret": "test-only", "client_id": "x",
                          "client_secret": "x",
                          "server_metadata_url": "https://example.invalid/.well-known/openid-configuration"}
    at.secrets["access"] = {"allowed_emails": ["a@x.org"]}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert "ctx" not in at.session_state            # no scenario, no numbers
    assert [b.label for b in at.button] == ["Sign in"]
    assert len(at.sidebar.file_uploader) == 0
