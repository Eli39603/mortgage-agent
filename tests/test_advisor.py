"""Advisor upgrade: rate table, existing obligations, age at the end of the loan,
amortization schedule, client edit, proposal history and the client PDF."""

import csv
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import intake
import proposal_pdf
import tools

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    for name in ("clients.csv", "tracks.csv", "income_growth.csv", "rates.csv"):
        (tmp_path / name).write_bytes((tools.DATA_DIR / name).read_bytes())
    (tmp_path / "proposals.csv").write_text(
        "client_id,alternative,advisor_note,recommended,saved_at\n", encoding="utf-8")
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    return tmp_path


def set_client(path: Path, client_id: int, **changes) -> None:
    with open(path / "clients.csv", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    for r in rows:
        if r["client_id"] == str(client_id):
            r.update({k: str(v) for k, v in changes.items()})
    with open(path / "clients.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


# ---------- rate table ----------

TABLE = [{"track": "prime", "ltv_max": 0.45, "years_max": 15, "annual_rate": 0.04},
         {"track": "prime", "ltv_max": 0.45, "years_max": 30, "annual_rate": 0.05},
         {"track": "prime", "ltv_max": 0.75, "years_max": 15, "annual_rate": 0.06},
         {"track": "prime", "ltv_max": 0.75, "years_max": 30, "annual_rate": 0.07}]


@pytest.mark.parametrize("ltv, years, rate", [
    (0.30, 10, 0.04), (0.30, 20, 0.05), (0.60, 10, 0.06), (0.60, 25, 0.07)])
def test_track_rate_picks_the_brackets_normal(ltv, years, rate):
    assert tools.track_rate("prime", ltv, years, TABLE, 0.99) == rate


def test_track_rate_bracket_limits_are_inclusive_boundary():
    assert tools.track_rate("prime", 0.45, 15, TABLE, 0.99) == 0.04
    assert tools.track_rate("prime", 0.4501, 15, TABLE, 0.99) == 0.06


@pytest.mark.parametrize("track, table", [("prime", []), ("fixed_unlinked", TABLE)])
def test_track_rate_falls_back_to_base_rate_empty(track, table):
    assert tools.track_rate(track, 0.5, 20, table, 0.033) == 0.033


def test_track_rate_outside_the_table_uses_base_rate_invalid():
    assert tools.track_rate("prime", 0.80, 20, TABLE, 0.055) == 0.055


def test_build_mix_uses_the_rate_table(tmp_data):
    r = tools.build_mix(104)
    table = tools._rate_table()
    for t in r["alternatives"][0]["tracks"]:
        assert t["annual_rate"] == tools.track_rate(t["track"], r["ltv"], r["years"], table, -1)
    assert r["rates"]["prime"] == tools.track_rate("prime", r["ltv"], r["years"], table, -1)


def test_higher_ltv_costs_more_business_rule():
    table = tools._rate_table()
    for track in tools.TEMPLATES["conservative"]:
        low = tools.track_rate(track, 0.40, 20, table, -1)
        high = tools.track_rate(track, 0.70, 20, table, -1)
        assert high > low


def test_longer_term_costs_more_on_fixed_tracks_only_business_rule():
    table = tools._rate_table()
    assert tools.track_rate("fixed_unlinked", 0.5, 30, table, -1) > tools.track_rate("fixed_unlinked", 0.5, 10, table, -1)
    assert tools.track_rate("prime", 0.5, 30, table, -1) == tools.track_rate("prime", 0.5, 10, table, -1)


def test_missing_rate_file_keeps_base_rates(tmp_data):
    (tmp_data / "rates.csv").unlink()
    r = tools.build_mix(104)
    assert r["rates"] == {t: info["annual_rate"] for t, info in tools._tracks().items()}


# ---------- existing obligations ----------

def test_obligations_default_to_zero_normal(tmp_data):
    assert tools.get_client_profile(104)["monthly_obligations"] == 0
    assert tools.build_mix(104)["monthly_obligations"] == 0


def test_obligations_raise_pti_business_rule(tmp_data):
    before = tools.build_mix(104)
    set_client(tmp_data, 104, monthly_obligations=1500)
    after = tools.build_mix(104)
    income = after["net_income_now"]
    for a, b in zip(before["alternatives"], after["alternatives"]):
        assert b["payment_now"] == a["payment_now"]
        assert b["pti_now"] == pytest.approx(a["pti_now"] + 1500 / income, abs=1e-4)
        assert b["pti_after_shock"] > a["pti_after_shock"]


def test_large_obligations_make_every_alternative_invalid_boundary(tmp_data):
    income = tools.get_client_profile(104)["net_income"]
    set_client(tmp_data, 104, monthly_obligations=income // 2)
    r = tools.build_mix(104)
    assert not any(a["valid"] for a in r["alternatives"])
    assert r["recommended"] is None


# ---------- age at the end of the loan ----------

def test_age_at_end_is_reported_normal(tmp_data):
    p = tools.get_client_profile(104)
    r = tools.build_mix(104)
    assert r["age_at_end"] == p["age"] + r["years"]


def test_age_limit_boundary(tmp_data):
    set_client(tmp_data, 104, age=60)
    assert "error" not in tools.build_mix(104, years=25)          # ends at 85: allowed
    r = tools.build_mix(104, years=26)                             # ends at 86
    assert "age-85" in r["error"] and r["age_at_end"] == 86 and r["max_years"] == 25


def test_age_warning_in_the_questionnaire_is_not_an_error():
    answers = {"age": 70, "goal_years": 25}
    assert "95" in intake.age_warning(answers)
    assert intake.age_warning({"age": 30, "goal_years": 25}) is None


# ---------- amortization schedule ----------

def test_schedule_repays_the_loan_normal(tmp_data):
    r = tools.build_mix(104)
    for a in r["alternatives"]:
        s = tools.amortization_schedule(a, r["years"])
        assert len(s) == r["years"]
        assert s[-1]["balance"] == 0
        assert sum(row["principal"] for row in s) == pytest.approx(r["loan_amount"], abs=r["years"])
        assert s[0]["interest"] > s[-1]["interest"]                # Spitzer: interest falls over time


def test_schedule_one_year_boundary():
    a = {"tracks": [{"amount": 120_000, "annual_rate": 0.0}]}
    assert tools.amortization_schedule(a, 1) == [
        {"year": 1, "paid": 120_000, "interest": 0, "principal": 120_000, "balance": 0}]


# ---------- intake: obligations, edit, history, rates ----------

def answers(**kw):
    a = dict(full_name="ישראל ישראלי", age=30, earners=2, children=1, occupation="teacher",
             employment_type="salaried", seniority_years=4, net_income=20000, monthly_obligations=1200,
             income_outlook="stable", property_price=1_800_000, equity=600_000, dwelling_type="sole",
             goal_years=25, goal_max_payment=None, goal_early_repay_year=None,
             volatility_tolerance="medium", goal_low_cpi=False, plans_text="")
    a.update(kw)
    return a


@pytest.mark.parametrize("value", [-1, 20000, 1.5, "100", True])
def test_obligations_validation_invalid(value):
    assert any(p.startswith("monthly_obligations") for p in intake.validate(answers(monthly_obligations=value)))


def test_add_client_saves_obligations(tmp_data):
    r = intake.add_client(answers())
    assert tools.get_client_profile(r["client_id"])["monthly_obligations"] == 1200


def test_update_client_changes_only_that_client(tmp_data):
    other = tools.get_client_profile(105)
    r = intake.update_client(104, answers(full_name="דוד רוזן", net_income=25000))
    assert r == {"saved": True, "client_id": 104, "full_name": "דוד רוזן"}
    p = tools.get_client_profile(104)
    assert p["net_income"] == 25000 and p["loan_amount"] == 1_200_000 and p["monthly_obligations"] == 1200
    assert tools.get_client_profile(105) == other
    assert len(tools._read_csv("clients.csv")) == 48


def test_update_client_invalid_or_unknown(tmp_data):
    before = (tmp_data / "clients.csv").read_bytes()
    assert "age" in intake.update_client(104, answers(age=10))["error"]
    assert "not found" in intake.update_client(999, answers())["error"]
    assert (tmp_data / "clients.csv").read_bytes() == before


def test_proposals_for_lists_newest_first(tmp_data):
    assert intake.proposals_for(104) == []
    with open(tmp_data / "proposals.csv", "a", newline="", encoding="utf-8") as f:
        f.write("104,balanced,ראשון,flexible,2026-01-01T10:00:00\n")
        f.write("105,flexible,אחר,flexible,2026-01-02T10:00:00\n")
        f.write("104,conservative,שני,flexible,2026-01-03T10:00:00\n")
    assert [p["advisor_note"] for p in intake.proposals_for(104)] == ["שני", "ראשון"]


def test_save_rates_normal_and_invalid(tmp_data):
    rows = tools._rate_table()
    rows[0]["annual_rate"] = 0.061
    assert intake.save_rates(rows) == {"saved": True, "rows": len(rows)}
    assert tools._rate_table()[0]["annual_rate"] == 0.061
    for bad in (0, -0.01, 0.25, "5%"):
        changed = [dict(r) for r in rows]
        changed[1]["annual_rate"] = bad
        assert "ריבית חייבת" in intake.save_rates(changed)["error"]
    assert "מבנה הטבלה" in intake.save_rates(rows[1:])["error"]   # structure changed
    assert tools._rate_table() == rows


# ---------- client PDF ----------

def test_pdf_is_built_for_each_alternative(tmp_data):
    r = tools.build_mix(104)
    for name in tools.TEMPLATES:
        data = proposal_pdf.build_pdf(r, name, "הערה")
        assert data.startswith(b"%PDF") and len(data) > 5000


def test_pdf_without_recommendation(tmp_data):
    income = tools.get_client_profile(104)["net_income"]
    set_client(tmp_data, 104, monthly_obligations=income // 2)
    r = tools.build_mix(104)
    assert proposal_pdf.build_pdf(r).startswith(b"%PDF")


# ---------- app ----------

def test_analysis_shows_schedule_and_pdf_button():
    result = tools.build_mix(104)
    at = AppTest.from_file(APP, default_timeout=30).run()             # initializes the session
    at.session_state.messages = [
        {"role": "user", "content": "נתח את לקוח 104"},
        {"role": "assistant", "content": "המלצה: גמישה", "error": None,
         "steps": [{"tool": "build_mix", "args": {"client_id": 104}, "result": result}]}]
    at.run()
    assert not at.exception
    assert at.radio(key="amort_1_0").value == result["recommended"]


def test_clients_page_edit_form_opens(tmp_data):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="nav_clients").click().run()
    at.text_input[0].input("דוד רוזן").run()
    at.session_state.edit_client = 104
    at.run()
    assert not at.exception
    assert any(t.value == "דוד רוזן" for t in at.text_input)       # the form is filled with the client


# ---------- advisor layout: sidebar, dashboard, client card, rates screen ----------

def test_home_dashboard_and_sidebar():
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert len(at.sidebar.selectbox) == 1                           # requirement 6: model picker in the sidebar
    keys = {b.key for b in at.sidebar.button}
    assert {"nav_chat", "nav_clients", "nav_intake", "nav_rates"} <= keys
    assert any("48" in m.value for m in at.markdown if "לקוחות בתיק" in m.value)


def test_rates_screen_shows_chart_and_editor():
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="nav_rates").click().run()
    assert not at.exception
    assert at.radio(key="rates_term").value == 25
    assert len(at.dataframe(key="rates_table").value) == len(tools._rate_table())


def test_client_card_has_tabs_with_the_analysis():
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.button(key="nav_clients").click().run()
    at.text_input[0].input("דוד רוזן").run()
    at.session_state["clients_table"] = {"selection": {"rows": [0], "columns": []}}
    at.run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["פרטי השאלון", "ניתוח ותמהיל", "היסטוריית הצעות"]
    choice = next(sb for sb in at.selectbox if sb.label == "החלופה שנבחרה")
    assert choice.value == tools.build_mix(104)["recommended"]   # the save form starts at the recommendation
    assert any(b.key == "ask_agent" for b in at.button)
