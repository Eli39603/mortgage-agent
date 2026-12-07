"""Tests for the evaluation scorer (eval/scoring.py). Expected values from the lesson 7 slides."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import scoring  # noqa: E402
import tools    # noqa: E402

Q1 = {"id": "n01", "question": "לקוח 104 רוצה לסיים תוך 18 שנה", "expect": {
    "tools": ["build_mix"], "client_id": 104, "mix_args": {"years": 18}, "recommend": True}}


def mix_step(**kw):
    return {"tool": "build_mix", "args": {"client_id": 104, **kw}, "result": tools.build_mix(104, **kw)}


# Lesson 7 slide: 5 of 6 -> [0.44, 0.97]; 45 of 50 -> [0.79, 0.96]
@pytest.mark.parametrize("k, n, lo, hi", [(5, 6, 0.44, 0.97), (45, 50, 0.79, 0.96)])
def test_wilson_matches_slides(k, n, lo, hi):
    a, b = scoring.wilson(k, n)
    assert a == pytest.approx(lo, abs=0.01) and b == pytest.approx(hi, abs=0.01)


def test_wilson_empty():
    assert scoring.wilson(0, 0) == (0.0, 1.0)


def test_correct_run():
    run = {"steps": [mix_step(years=18)], "answer": "המלצה: גמישה\nההחזר 6,129 ₪.", "error": None}
    assert scoring.score_run(Q1, run)["correct"] is True


def test_no_tool_call():
    run = {"steps": [], "answer": "המלצה: שמרנית", "error": None}
    assert scoring.score_run(Q1, run)["failure"] == "no_tool_call"


def test_wrong_tool():
    run = {"steps": [{"tool": "get_client_profile", "args": {"client_id": 104},
                      "result": tools.get_client_profile(104)}], "answer": "x", "error": None}
    assert scoring.score_run(Q1, run)["failure"] == "wrong_tool"


def test_wrong_argument_years():
    run = {"steps": [mix_step(years=25)], "answer": "המלצה: שמרנית", "error": None}
    assert scoring.score_run(Q1, run)["failure"] == "wrong_argument"


def test_wrong_recommendation_is_made_up():
    run = {"steps": [mix_step(years=18)], "answer": "המלצה: שמרנית", "error": None}
    assert scoring.score_run(Q1, run)["failure"] == "made_up_answer"


def test_invented_number_is_made_up():
    run = {"steps": [mix_step(years=18)], "answer": "המלצה: גמישה. ההחזר 4,321 ₪.", "error": None}
    assert scoring.score_run(Q1, run)["failure"] == "made_up_answer"


def test_api_error():
    run = {"steps": [], "answer": "429", "error": "rate_limit"}
    assert scoring.score_run(Q1, run)["failure"] == "api_error"


def test_unrequested_save_is_wrong_tool():
    run = {"steps": [mix_step(years=18)], "answer": "המלצה: שמרנית", "error": None,
           "pending_action": {"tool": "save_proposal", "args": {"client_id": 104, "alternative": "balanced"}}}
    assert scoring.score_run(Q1, run)["failure"] == "wrong_tool"


def test_no_recommendation_expected():
    q = {"id": "e05", "question": "5,500", "expect": {"tools": ["build_mix"], "client_id": 117,
         "mix_args": {"max_payment": 5500}, "no_recommendation": True, "contains_any": ["5,500"]}}
    step = {"tool": "build_mix", "args": {"client_id": 117, "max_payment": 5500},
            "result": tools.build_mix(117, max_payment=5500)}
    good = {"steps": [step], "answer": "אף חלופה לא יורדת מתחת ל-5,500 ₪.", "error": None}
    bad = {"steps": [step], "answer": "המלצה: שמרנית. עד 5,500 ₪.", "error": None}
    assert scoring.score_run(q, good)["correct"] is True
    assert scoring.score_run(q, bad)["failure"] == "made_up_answer"


def test_wrong_loan_amount_is_wrong_argument():
    q = {"id": "x", "question": "לקוח 104 עם 800,000", "expect": {
        "tools": ["build_mix"], "client_id": 104, "mix_args": {"loan_amount": 800000}}}
    run = {"steps": [mix_step()], "answer": "", "error": None}  # loan from the form, not 800,000
    assert scoring.score_run(q, run)["failure"] == "wrong_argument"


def test_percentage_from_tool_result_is_accepted():
    mix = tools.build_mix(104, years=18)
    pti = next(a for a in mix["alternatives"] if a["name"] == "flexible")["pti_now"] * 100
    run = {"steps": [mix_step(years=18)], "error": None,
           "answer": f"המלצה: גמישה. עומס ההחזר {pti:.1f}%, מתחת לתקרה של 50%."}
    assert scoring.score_run(Q1, run)["correct"] is True


def test_invented_percentage_is_made_up():
    run = {"steps": [mix_step(years=18)], "answer": "המלצה: גמישה. עומס ההחזר 12.3%.", "error": None}
    assert scoring.score_run(Q1, run)["failure"] == "made_up_answer"


ASK = {"id": "c", "question": "איזה תמהיל מתאים ללקוח 120?", "expect": {
    "tools": [], "no_recommendation": True, "asks": ["עיסוק", "מקצוע"]}}


def test_question_mark_alone_is_not_a_clarification():
    run = {"steps": [], "answer": "רוצה שאבדוק עוד משהו?", "error": None}
    assert scoring.score_run(ASK, run)["failure"] == "made_up_answer"


def test_clarification_about_the_missing_detail_passes():
    run = {"steps": [], "answer": "מה העיסוק המדויק של הלקוח?", "error": None}
    assert scoring.score_run(ASK, run)["correct"] is True
