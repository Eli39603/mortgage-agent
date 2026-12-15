"""Unit tests for tools.py. Expected values come from SPEC.md, not from the code.

Categories per tool (lesson 8): normal, boundary, empty/missing, invalid, business rule.
Anchor clients (data/generate.py): 104, 117, 120 (unknown occupation),
121 (missing income), 122 (LTV > 75%), 123 (unaffordable), 143-148 (questionnaire cases).
"""

import csv

import pytest

import tools

ALT_NAMES = {"conservative", "balanced", "flexible"}


# ---------- helpers (oracle values from known formulas) ----------

def test_monthly_payment_known_value():
    # Standard annuity table: 100,000 at 6% for 30 years -> 599.55 per month.
    assert tools.monthly_payment(100_000, 0.06, 30) == pytest.approx(599.55, abs=0.01)


def test_monthly_payment_zero_rate_boundary():
    assert tools.monthly_payment(120_000, 0.0, 10) == pytest.approx(1000.0)


def test_total_paid_without_inflation_is_payments_times_months():
    expected = tools.monthly_payment(100_000, 0.05, 20) * 240
    assert tools.total_paid(100_000, 0.05, 20, 0.0) == pytest.approx(expected)


def test_total_paid_zero_rate_with_inflation():
    # 0% rate, 1 year, 2% CPI: each monthly payment 100,000/12 is indexed by (1.02)^(k/12).
    expected = sum(100_000 / 12 * 1.02 ** (k / 12) for k in range(1, 13))
    assert tools.total_paid(100_000, 0.0, 1, 0.02) == pytest.approx(expected)


def test_linked_track_costs_more_with_cpi_assumption():
    assert tools.total_paid(100_000, 0.033, 20, 0.02) > tools.total_paid(100_000, 0.033, 20, 0.0)


def test_remaining_balance_boundaries():
    assert tools.remaining_balance(100_000, 0.05, 20, 0) == pytest.approx(100_000)
    assert tools.remaining_balance(100_000, 0.05, 20, 20) == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize("pti, mark", [
    (0.30, "ok"), (0.40, "ok"), (0.4001, "warn"), (0.50, "warn"), (0.5001, "fail"),
])
def test_pti_mark_thresholds_inclusive(pti, mark):
    assert tools.pti_mark(pti) == mark


# ---------- risk profile (SPEC.md section 4 table) ----------

def base_profile(**kw):
    p = {"employment_type": "salaried", "seniority_years": 5, "earners": 2, "children": 0}
    p.update(kw)
    return p


def test_risk_profile_points_per_factor():
    rp = tools.risk_profile(base_profile(), "stable", None)
    points = {f["factor"]: f["points"] for f in rp["factors"]}
    assert points == {"employment": 1, "seniority": 1, "earners": 1, "children": 0,
                      "income_outlook": 0, "absorption": 0, "stated_tolerance": 0}
    assert rp["score"] == 3 and rp["preferred"] == "balanced"


@pytest.mark.parametrize("profile, outlook, preferred", [
    (base_profile(employment_type="self_employed", earners=1, seniority_years=0), "stable", "conservative"),  # -1
    (base_profile(seniority_years=0, earners=1), "stable", "balanced"),          # boundary: score 1
    (base_profile(), "moderate_up", "flexible"),                                  # boundary: score 4
    (base_profile(children=3), "moderate_up", "balanced"),                        # 3
    (base_profile(), "down", "balanced"),                                         # 1
    (base_profile(employment_type="self_employed", earners=1), "down", "conservative"),  # -1+1+0-2 = -2
])
def test_risk_profile_preferred_boundaries(profile, outlook, preferred):
    assert tools.risk_profile(profile, outlook, None)["preferred"] == preferred


def test_risk_profile_stated_low_tolerance_is_conservative():
    p = base_profile(seniority_years=0, earners=1)   # 1+0+0, stated low -1 = 0
    assert tools.risk_profile(p, "stable", None, stated_tolerance="low")["preferred"] == "conservative"


def test_risk_profile_zero_score_is_conservative():
    p = base_profile(employment_type="self_employed", earners=2, seniority_years=0)  # -1+0+1 = 0
    rp = tools.risk_profile(p, "stable", None)
    assert rp["score"] == 0 and rp["preferred"] == "conservative"


@pytest.mark.parametrize("year, shifted", [(7, True), (8, False), (None, False)])
def test_early_repay_shift_boundary(year, shifted):
    rp = tools.risk_profile(base_profile(), "stable", year)   # balanced before the shift
    assert rp["early_repay_shift"] is shifted
    assert rp["preferred"] == ("flexible" if shifted else "balanced")


def test_early_repay_shift_never_beyond_flexible():
    rp = tools.risk_profile(base_profile(), "strong_up", 3, stated_tolerance="high")
    assert rp["preferred"] == "flexible" and rp["early_repay_shift"] is False


# ---------- get_client_profile ----------

def test_profile_normal():
    p = tools.get_client_profile(104)
    assert p["client_id"] == 104
    assert p["occupation"] == "cs_student"
    assert p["net_income"] == 14000
    assert p["goal_years"] == 18
    assert p["income_outlook"] == "strong_up"
    assert p["plans_text"]


def test_profile_business_rule_loan_is_price_minus_equity():
    p = tools.get_client_profile(104)
    assert p["loan_amount"] == p["property_price"] - p["equity"] == 850_000


def test_profile_missing_income_is_reported():
    p = tools.get_client_profile(121)
    assert p["net_income"] is None
    assert "net_income" in p["missing_fields"]


def test_profile_optional_fields_are_not_missing():
    assert tools.get_client_profile(104)["missing_fields"] == []


def test_profile_unknown_occupation_flagged():
    assert tools.get_client_profile(120)["occupation_known"] is False


@pytest.mark.parametrize("bad, reason", [(999, "not found"), (0, "client_id"), (-1, "client_id"),
                                         ("abc", "client_id"), (None, "client_id"), (104.5, "client_id")])
def test_profile_invalid_or_unknown_id(bad, reason):
    assert reason in tools.get_client_profile(bad)["error"]


# ---------- project_income ----------

def test_income_growth_is_average_of_occupation_and_outlook():
    r = tools.project_income(104, 10)
    assert r["annual_growth"] == pytest.approx((0.12 + 0.10) / 2)
    incomes = {row["year"]: row["net_income"] for row in r["incomes"]}
    assert incomes[0] == 14000
    assert incomes[5] == 23591          # 14000 * 1.11^5
    assert len(r["incomes"]) == 11      # years 0..10


def test_income_outlook_override():
    r = tools.project_income(104, 5, income_outlook="down")
    assert r["income_outlook"] == "down"
    assert r["annual_growth"] == pytest.approx((0.12 - 0.03) / 2)


@pytest.mark.parametrize("years", [1, 30])
def test_income_years_boundary_ok(years):
    assert len(tools.project_income(104, years)["incomes"]) == years + 1


@pytest.mark.parametrize("years", [0, 31, -5, "ten"])
def test_income_years_invalid(years):
    assert "years" in tools.project_income(104, years)["error"]


def test_income_invalid_outlook():
    assert "income_outlook" in tools.project_income(104, 5, income_outlook="great")["error"]


def test_income_missing_income_error():
    assert "net_income" in tools.project_income(121)["error"]


def test_income_unknown_occupation_asks_to_clarify():
    r = tools.project_income(120)
    assert "income growth table" in r["error"]
    assert r.get("clarify") is True


def test_income_business_rule_flat_for_zero_growth():
    with open(tools.DATA_DIR / "clients.csv", encoding="utf-8") as f:
        pensioner = next(row for row in csv.DictReader(f)
                         if row["occupation"] == "pensioner" and row["income_outlook"] == "stable")
    r = tools.project_income(int(pensioner["client_id"]), 5)
    assert {row["net_income"] for row in r["incomes"]} == {int(pensioner["net_income"])}


# ---------- build_mix ----------

def test_mix_normal_three_alternatives():
    r = tools.build_mix(104)
    assert {a["name"] for a in r["alternatives"]} == ALT_NAMES
    assert r["loan_amount"] == 850_000 and r["years"] == 18


def test_mix_amounts_sum_to_loan_and_shares_to_one():
    for a in tools.build_mix(104)["alternatives"]:
        assert sum(t["amount"] for t in a["tracks"]) == 850_000
        assert sum(t["share"] for t in a["tracks"]) == pytest.approx(1.0)


def test_mix_business_rule_variable_share_at_most_two_thirds():
    for a in tools.build_mix(104)["alternatives"]:
        assert a["variable_share"] <= 0.6667


def test_mix_valid_alternatives_respect_pti_cap():
    for a in tools.build_mix(117)["alternatives"]:
        if a["valid"]:
            assert a["pti_now"] <= 0.50


def test_mix_ltv_above_75_is_error():
    assert "LTV" in tools.build_mix(122)["error"]


def test_mix_investment_dwelling_limit_50():
    r = tools.build_mix(147)            # investment dwelling, LTV 60%
    assert "LTV" in r["error"] and r["ltv_limit"] == 0.50


@pytest.mark.parametrize("years", [0, 31])
def test_mix_term_out_of_range_is_error(years):
    assert "years" in tools.build_mix(104, years=years)["error"]


def test_mix_term_boundary_30_ok():
    assert "error" not in tools.build_mix(104, years=30)


def test_mix_missing_income_and_unknown_occupation_are_errors():
    assert "net_income" in tools.build_mix(121)["error"]
    assert "income growth table" in tools.build_mix(120)["error"]


@pytest.mark.parametrize("bad", [{"income_outlook": "great"}, {"early_repay_year": 0},
                                 {"max_cpi_share": 1.5}, {"rate_shock": 0.2}])
def test_mix_invalid_arguments(bad):
    assert next(iter(bad)) in tools.build_mix(104, **bad)["error"]   # names the bad argument


def test_mix_unaffordable_has_no_recommendation():
    r = tools.build_mix(123)
    assert all(not a["valid"] for a in r["alternatives"])
    assert r["recommended"] is None
    assert r["reason"]


def test_mix_zero_cpi_cap_removes_linked_tracks():
    for a in tools.build_mix(104, max_cpi_share=0.0)["alternatives"]:
        assert a["cpi_share"] == pytest.approx(0.0)
        assert sum(t["amount"] for t in a["tracks"]) == 850_000


def test_mix_low_cpi_goal_is_default_cap():
    # Client 117 has goal_low_cpi = 1 -> cap 0.0 by default (SPEC section 4).
    for a in tools.build_mix(117)["alternatives"]:
        assert a["cpi_share"] == pytest.approx(0.0)


def test_mix_zero_rate_shock_keeps_payment():
    for a in tools.build_mix(104, rate_shock=0.0)["alternatives"]:
        assert a["payment_after_shock"] == a["payment_now"]


def test_mix_rate_shock_raises_payment_of_variable_mix():
    flexible = next(a for a in tools.build_mix(104)["alternatives"] if a["name"] == "flexible")
    assert flexible["payment_after_shock"] > flexible["payment_now"]


def test_mix_pti_by_year_matches_now_and_5_years():
    for a in tools.build_mix(104)["alternatives"]:
        by_year = {row["year"]: row["pti"] for row in a["pti_by_year"]}
        assert by_year[0] == a["pti_now"]
        assert by_year[5] == a["pti_in_5_years"]
        assert len(a["pti_by_year"]) == 11          # years 0..10 (term 18 > 10)


def test_mix_pti_by_year_stops_at_term():
    a = tools.build_mix(104, years=6)["alternatives"][0]
    assert [row["year"] for row in a["pti_by_year"]] == list(range(7))


def test_mix_exactly_one_cheapest_marked_ok():
    alts = tools.build_mix(104)["alternatives"]
    cheapest = min(alts, key=lambda a: a["total_interest"])
    assert cheapest["criteria"]["total_cost"] == "ok"
    assert sum(a["criteria"]["total_cost"] == "ok" for a in alts) == 1


def test_mix_max_payment_goal_filters_recommendation():
    r = tools.build_mix(104, max_payment=1000)   # impossible cap
    assert all(not a["meets_max_payment"] for a in r["alternatives"])
    assert r["recommended"] is None


def test_mix_no_prepay_fee_without_early_repay_goal():
    for a in tools.build_mix(117)["alternatives"]:   # 117 has no early-repay goal
        assert a["prepay_fee_estimate"] == 0


def test_mix_prime_has_lowest_prepay_fee():
    alts = {a["name"]: a for a in tools.build_mix(104, early_repay_year=5)["alternatives"]}
    assert alts["flexible"]["prepay_fee_estimate"] < alts["conservative"]["prepay_fee_estimate"]


# ---------- recommendation follows the risk profile (SPEC.md section 4) ----------

def test_recommendation_is_preferred_when_it_qualifies():
    r = tools.build_mix(104)           # score 6 -> flexible, all alternatives qualify
    assert r["risk_profile"]["preferred"] == "flexible"
    assert r["recommended"] == "flexible"


def test_recommendation_changes_with_plans_early_repay():
    # 143: balanced profile; an early repayment in year 4 (from plans_text) shifts to flexible.
    assert tools.build_mix(143)["recommended"] == "balanced"
    assert tools.build_mix(143, early_repay_year=4)["recommended"] == "flexible"


def test_recommendation_changes_with_income_outlook():
    # 144: moderate_up -> balanced; plans_text says income will drop -> conservative.
    assert tools.build_mix(144)["recommended"] == "balanced"
    assert tools.build_mix(144, income_outlook="down")["recommended"] == "conservative"


def test_recommendation_nearest_when_preferred_excluded_by_cap():
    # 146 with a stated high tolerance: flexible profile, but the 6,500 cap from plans_text
    # excludes flexible -> balanced.
    assert tools.build_mix(146, stated_tolerance="high")["recommended"] == "flexible"
    r = tools.build_mix(146, max_payment=6500, stated_tolerance="high")
    flexible = next(a for a in r["alternatives"] if a["name"] == "flexible")
    assert flexible["meets_max_payment"] is False
    assert r["recommended"] == "balanced"


def test_recommend_tie_goes_to_more_conservative():
    alt = lambda name: {"name": name, "valid": True, "meets_max_payment": True,   # noqa: E731
                        "criteria": {"rate_rise": "ok"}}
    rec, _ = tools._recommend([alt("conservative"), alt("flexible")], "balanced")
    assert rec == "conservative"


def test_recommend_skips_rate_rise_failures_when_possible():
    def alt(name, rr):
        return {"name": name, "valid": True, "meets_max_payment": True, "criteria": {"rate_rise": rr}}
    rec, _ = tools._recommend([alt("conservative", "ok"), alt("balanced", "ok"), alt("flexible", "fail")],
                              "flexible")
    assert rec == "balanced"
    rec, _ = tools._recommend([alt("flexible", "fail")], "flexible")   # no resilient candidate
    assert rec == "flexible"


# ---------- save_proposal ----------

@pytest.fixture
def tmp_data(tmp_path, monkeypatch):
    for name in ("clients.csv", "tracks.csv", "income_growth.csv"):
        (tmp_path / name).write_bytes((tools.DATA_DIR / name).read_bytes())
    (tmp_path / "proposals.csv").write_text(
        "client_id,alternative,advisor_note,recommended,saved_at\n", encoding="utf-8")
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    return tmp_path


def test_save_normal_writes_one_row(tmp_data):
    r = tools.save_proposal(104, "balanced", "מעדיף יציבות")
    assert r["saved"] is True
    with open(tmp_data / "proposals.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["alternative"] == "balanced"
    assert rows[0]["advisor_note"] == "מעדיף יציבות"
    assert rows[0]["recommended"] == "flexible"


def test_save_empty_note_allowed(tmp_data):
    assert tools.save_proposal(104, "flexible", "")["saved"] is True


def test_save_note_too_long_is_error(tmp_data):
    assert "advisor_note" in tools.save_proposal(104, "flexible", "x" * 301)["error"]


@pytest.mark.parametrize("client_id, alt, reason", [(999, "balanced", "not found"),
                                                    (104, "aggressive", "alternative"),
                                                    ("abc", "balanced", "client_id")])
def test_save_invalid_input_writes_nothing(tmp_data, client_id, alt, reason):
    assert reason in tools.save_proposal(client_id, alt, "note")["error"]
    with open(tmp_data / "proposals.csv", encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 0


def test_save_keeps_the_recommendation_that_was_shown(tmp_data):
    shown = tools.build_mix(104, years=30, max_payment=4000)  # differs from the default run
    r = tools.save_proposal(104, "conservative", "", analysis=shown)
    assert r["saved"] is True and r["recommended"] == (shown["recommended"] or "")


def test_save_rejects_analysis_of_another_client(tmp_data):
    assert "117" in tools.save_proposal(104, "balanced", "", analysis=tools.build_mix(117))["error"]


def test_save_rejects_alternative_not_in_analysis(tmp_data):
    shown = dict(tools.build_mix(104), alternatives=[])
    assert "החלופה" in tools.save_proposal(104, "balanced", "", analysis=shown)["error"]


@pytest.mark.parametrize("years", [1, 3, 5, 30])
def test_pti_after_the_loan_ends_is_zero(years):
    r = tools.build_mix(143, years=years)  # 143 has no early repayment in the form
    for a in r["alternatives"]:
        if years <= 5:
            assert a["pti_in_5_years"] == 0
        else:
            assert a["pti_in_5_years"] > 0
        assert all(p["pti"] == 0 for p in a["pti_by_year"] if p["year"] >= years)
        assert all(p["pti"] > 0 for p in a["pti_by_year"] if p["year"] < years)


def test_early_repay_after_the_loan_ends_is_error():
    assert "early_repay_year" in tools.build_mix(104, years=10, early_repay_year=10)["error"]
    assert "error" not in tools.build_mix(104, years=10, early_repay_year=9)


# ---------- get_client_profile by name ----------

def test_profile_by_full_name_normal():
    p = tools.get_client_profile(full_name="דוד רוזן")
    assert p["client_id"] == 104


def test_profile_by_name_ignores_extra_spaces():
    assert tools.get_client_profile(full_name="  דוד   רוזן ")["client_id"] == 104


def test_profile_by_name_unknown():
    assert "no client named" in tools.get_client_profile(full_name="אין כזה לקוח")["error"]


@pytest.mark.parametrize("bad", ["", "   ", None, 5])
def test_profile_by_name_invalid(bad):
    assert "client_id" in tools.get_client_profile(full_name=bad)["error"]   # no usable name, no id


def test_profile_by_ambiguous_name_asks_to_clarify():
    rows = tools._read_csv("clients.csv")
    first = rows[0]["full_name"].split()[0]
    expected = {int(r["client_id"]) for r in rows if first in r["full_name"].split()}
    assert len(expected) > 1  # the data has repeated first names
    r = tools.get_client_profile(full_name=first)
    assert r["error"].startswith("clarify")
    assert {c["client_id"] for c in r["candidates"]} == expected


def test_find_by_name_exact_match_wins_over_partial():
    rows = [{"full_name": "דנה כהן"}, {"full_name": "דנה כהן לוי"}]
    assert tools.find_clients_by_name(rows, "דנה כהן") == [rows[0]]


def test_find_by_name_same_full_name_twice_returns_both():
    rows = [{"full_name": "דנה כהן"}, {"full_name": "דנה  כהן"}]
    assert tools.find_clients_by_name(rows, "דנה כהן") == rows


def test_profile_client_id_wins_over_name():
    assert tools.get_client_profile(104, full_name="שם אחר")["client_id"] == 104



# ---------- absorption capacity (computed, not self-reported) ----------

@pytest.mark.parametrize("pti, points", [(None, 0), (0.30, 2), (0.3001, 0), (0.40, 0), (0.4001, -2)])
def test_absorption_points_thresholds_inclusive(pti, points):
    assert tools.absorption_points(pti) == points


def test_absorption_uses_balanced_pti_after_shock():
    r = tools.build_mix(104)
    balanced = next(a for a in r["alternatives"] if a["name"] == "balanced")
    rp = r["risk_profile"]
    assert rp["pti_after_shock_balanced"] == balanced["pti_after_shock"]
    points = {f["factor"]: f["points"] for f in rp["factors"]}
    assert points["absorption"] == tools.absorption_points(balanced["pti_after_shock"])


def test_questionnaire_self_report_is_ignored():
    # client 104's stored self-report does not change the risk profile
    points = {f["factor"]: f["points"] for f in tools.build_mix(104)["risk_profile"]["factors"]}
    assert "volatility_tolerance" not in points and points["stated_tolerance"] == 0


def test_stated_tolerance_moves_score_by_one():
    base = tools.build_mix(104)["risk_profile"]["score"]
    assert tools.build_mix(104, stated_tolerance="high")["risk_profile"]["score"] == base + 1
    assert tools.build_mix(104, stated_tolerance="low")["risk_profile"]["score"] == base - 1


def test_invalid_stated_tolerance_is_error():
    assert "stated_tolerance" in tools.build_mix(104, stated_tolerance="very_low")["error"]


# ---- Boundary values found by mutation testing (lesson 8, part C) ----
# Each test sits exactly on a limit from the spec; a "<" in place of "<=" (or ">=" for ">") fails it.

def test_mix_ltv_exactly_75_is_allowed():
    # client 104: property 1,300,000; 975,000 / 1,300,000 = 75% exactly (limit is "above 75%")
    assert "error" not in tools.build_mix(104, loan_amount=975_000)


def test_mix_rate_shock_exactly_10_percent_is_allowed():
    assert tools.build_mix(104, rate_shock=0.10)["rate_shock"] == 0.10


def test_save_note_exactly_300_chars_is_allowed(tmp_data):
    assert tools.save_proposal(104, "flexible", "x" * 300)["saved"] is True


def _alternative_with_flat_payments(monkeypatch, shares, loan, income):
    # Payment = 1% of the amount on every track, with or without a rate shock, so PTI is known exactly.
    monkeypatch.setattr(tools, "monthly_payment", lambda amount, rate, years: amount / 100)
    return tools._build_alternative("balanced", shares, tools._tracks(), loan, 25, [income] * 31,
                                    0.02, None, None)


def test_alternative_pti_exactly_50_percent_is_valid_and_passes_rate_rise(monkeypatch):
    # payment 10,000 / income 20,000 = 50% = PTI_MAX: allowed ("up to 50%")
    alt = _alternative_with_flat_payments(monkeypatch, tools.TEMPLATES["conservative"], 1_000_000, 20_000)
    assert alt["pti_now"] == 0.5 and alt["pti_after_shock"] == 0.5
    assert alt["valid"] is True
    assert alt["criteria"]["rate_rise"] == "ok"


def test_alternative_variable_share_exactly_two_thirds_is_valid(monkeypatch):
    shares = {"prime": 1 / 3, "variable_5y_linked": 1 / 3, "fixed_unlinked": 1 / 3, "fixed_cpi_linked": 0.0}
    alt = _alternative_with_flat_payments(monkeypatch, shares, 900_000, 10**9)
    assert alt["variable_share"] == pytest.approx(2 / 3, abs=1e-4)
    assert alt["valid"] is True


# ---------- occupation override (advisor confirmed the closest field) ----------

def test_income_unknown_occupation_lists_known_options():
    r = tools.project_income(120)
    keys = [o["occupation"] for o in r["known_occupations"]]
    assert "software_engineer" in keys and all(o["label_he"] for o in r["known_occupations"])


def test_income_occupation_override_uses_that_growth():
    r = tools.project_income(120, years=5, occupation="software_engineer")
    assert "error" not in r
    assert r["occupation"] == "software_engineer"
    assert r["occupation_growth"] == tools._growth()["software_engineer"]["annual_growth"]


def test_income_invalid_occupation_override_is_error():
    r = tools.project_income(120, occupation="data_analyst")
    assert "occupation must be one of" in r["error"] and "known_occupations" in r


def test_mix_occupation_override_builds_mix_for_unknown_occupation():
    r = tools.build_mix(120, occupation="software_engineer")
    assert "error" not in r
    assert r["occupation"] == "software_engineer"
    assert len(r["alternatives"]) == 3


def test_mix_without_override_keeps_questionnaire_occupation():
    assert tools.build_mix(104)["occupation"] == tools.get_client_profile(104)["occupation"]
