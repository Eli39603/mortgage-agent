"""Smoke test: the Streamlit app starts and renders without an exception (no model call)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_app_renders_home_page():
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any("לקוח 104" in b.label for b in at.button)
