"""Tests for the new-client questionnaire (intake.py)."""

import pytest

import intake
import tools


@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    for name in ("clients.csv", "tracks.csv", "income_growth.csv"):
        (tmp_path / name).write_bytes((tools.DATA_DIR / name).read_bytes())
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    return tmp_path


def answers(**kw):
    a = dict(full_name="ישראל ישראלי", age=30, earners=2, children=1, occupation="teacher", employment_type="salaried",
             seniority_years=4, net_income=20000, income_outlook="stable", property_price=1_800_000,
             equity=600_000, dwelling_type="sole", goal_years=25, goal_max_payment=None,
             goal_early_repay_year=None, volatility_tolerance="medium", goal_low_cpi=False,
             plans_text="בעוד 3 שנים נקבל ירושה ונרצה לפרוע חלק.")
    a.update(kw)
    return a


def test_add_client_normal_gets_next_id_and_is_readable(tmp_data):
    r = intake.add_client(answers())
    assert r == {"saved": True, "client_id": 149, "full_name": "ישראל ישראלי"}
    p = tools.get_client_profile(149)
    assert p["full_name"] == "ישראל ישראלי"
    assert p["loan_amount"] == 1_200_000
    assert p["plans_text"] == "בעוד 3 שנים נקבל ירושה ונרצה לפרוע חלק."
    assert p["goal_max_payment"] is None and p["missing_fields"] == []
    assert tools.build_mix(149)["recommended"] in {"conservative", "balanced", "flexible"}


def test_multiline_plans_are_saved_on_one_line(tmp_data):
    intake.add_client(answers(plans_text="שורה 1\nשורה 2"))
    assert tools.get_client_profile(149)["plans_text"] == "שורה 1 שורה 2"


def test_other_occupation_is_saved_and_needs_clarification(tmp_data):
    intake.add_client(answers(occupation="צלם חתונות"))
    assert tools.get_client_profile(149)["occupation_known"] is False
    assert tools.project_income(149).get("clarify") is True


@pytest.mark.parametrize("field, value", [
    ("age", 17), ("age", 81), ("goal_years", 31), ("earners", 3), ("net_income", "abc"),
    ("income_outlook", "great"), ("dwelling_type", "boat"), ("occupation", " "),
    ("goal_max_payment", 0), ("plans_text", "x" * 501), ("equity", 1_800_000),
])
def test_invalid_answers_are_rejected_and_nothing_written(tmp_data, field, value):
    before = (tmp_data / "clients.csv").read_text(encoding="utf-8")
    r = intake.add_client(answers(**{field: value}))
    assert "error" in r and field in r["error"]
    assert (tmp_data / "clients.csv").read_text(encoding="utf-8") == before


@pytest.mark.parametrize("field, value", [("age", 18), ("age", 80), ("goal_years", 30), ("children", 0)])
def test_boundaries_accepted(tmp_data, field, value):
    assert intake.add_client(answers(**{field: value}))["saved"] is True


@pytest.mark.parametrize("name", ["", "   ", "א" * 61])
def test_full_name_is_required(tmp_data, name):
    assert any(p.startswith("full_name") for p in intake.validate(answers(full_name=name)))


def test_build_mix_returns_the_clients_name():
    assert tools.build_mix(104)["full_name"] == tools.get_client_profile(104)["full_name"] != ""


def test_new_client_without_self_reported_tolerance(tmp_data):
    a = answers()
    a.pop("volatility_tolerance")
    assert intake.validate(a) == []
    cid = intake.add_client(a)["client_id"]
    assert "error" not in tools.build_mix(cid)
