"""Smoke test: the Streamlit app starts and renders without an exception (no model call)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_app_renders_home_page():
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert any("לקוח 104" in b.label for b in at.button)


def _app_with(messages):
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=30)
    at.session_state["messages"] = messages
    at.session_state["pending"] = None
    at.session_state["queued"] = None
    at.session_state["mode"] = "💬 ייעוץ"
    at.session_state["model"] = next(iter(__import__("agent").MODELS))
    at.session_state["new_client"] = None
    at.session_state["saved_client"] = None
    return at.run()


def _answer(result):
    return {"role": "assistant", "content": "תשובה", "error": None,
            "steps": [{"tool": "build_mix", "args": {"client_id": 143}, "result": result}]}


def test_follow_up_does_not_repeat_the_same_analysis():
    import tools
    result = tools.build_mix(143)
    at = _app_with([{"role": "user", "content": "נתח"}, _answer(result),
                    {"role": "user", "content": "שאלת המשך"}, _answer(result)])
    assert not at.exception
    assert len(at.toggle) == 1  # the second, identical analysis hides behind "הצג ניתוח מלא"


def test_changed_analysis_is_shown_in_full():
    import tools
    at = _app_with([{"role": "user", "content": "נתח"}, _answer(tools.build_mix(143)),
                    {"role": "user", "content": "ומה אם הריבית תעלה ב-3%?"},
                    _answer(tools.build_mix(143, rate_shock=0.03))])
    assert not at.exception
    assert len(at.toggle) == 0
