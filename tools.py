"""The 4 agent tools (SPEC.md sections 2 and 4).

Every tool is deterministic, returns a JSON-serializable dict, and returns
{"error": "..."} instead of raising. All calculations live here, not in the model.
"""

from datetime import datetime
from pathlib import Path

import storage

DATA_DIR = Path(__file__).resolve().parent / "data"

PTI_OK = 0.40
PTI_MAX = 0.50
LTV_LIMITS = {"sole": 0.75, "replacement": 0.70, "investment": 0.50}
VARIABLE_MAX = 2 / 3
MAX_YEARS = 30
NOTE_MAX_LEN = 300
PTI_CHART_YEARS = 10   # pti_by_year covers years 0..10 (or the term, if shorter)
CPI_ASSUMPTION = 0.02  # stated assumption for total cost of CPI-linked tracks, not a forecast
EARLY_REPAY_SHIFT_YEARS = 7
# Absorption capacity: PTI of the balanced alternative after the rate shock.
# At or below this the client can absorb a rate rise well (+2); above PTI_OK it is weak (-2).
ABSORB_STRONG_PTI = 0.30
TOLERANCES = ("low", "medium", "high")
MAX_AGE_AT_END = 85    # common bank policy (not Directive 329): the loan ends by this age

OUTLOOK_GROWTH = {"down": -0.03, "stable": 0.0, "moderate_up": 0.04, "strong_up": 0.10}
ORDER = ["conservative", "balanced", "flexible"]

# Mix templates: share of the loan per track (SPEC.md section 4).
TEMPLATES = {
    "conservative": {"prime": 0.20, "fixed_unlinked": 0.50, "fixed_cpi_linked": 0.30, "variable_5y_linked": 0.00},
    "balanced":     {"prime": 0.33, "fixed_unlinked": 0.34, "fixed_cpi_linked": 0.00, "variable_5y_linked": 0.33},
    "flexible":     {"prime": 0.66, "fixed_unlinked": 0.34, "fixed_cpi_linked": 0.00, "variable_5y_linked": 0.00},
}
ALT_LABELS_HE = {"conservative": "שמרנית", "balanced": "מאוזנת", "flexible": "גמישה"}

INT_FIELDS = ("client_id", "age", "earners", "children", "seniority_years", "net_income",
              "equity", "property_price", "loan_amount", "goal_years", "goal_max_payment",
              "goal_early_repay_year", "goal_low_cpi", "monthly_obligations")
OPTIONAL_FIELDS = ("goal_max_payment", "goal_early_repay_year", "goal_low_cpi", "plans_text",
                   "volatility_tolerance",  # legacy self-report, no longer asked or used
                   "monthly_obligations")


# ---------- data access ----------

def _read_csv(name: str) -> list[dict]:
    """Rows of a data table: a CSV in data/, or Supabase in the live app (storage.py)."""
    return storage.read_rows(DATA_DIR, name)


def _tracks() -> dict[str, dict]:
    return {
        row["track"]: {
            "annual_rate": float(row["annual_rate"]),
            "is_variable": row["is_variable"] == "1",
            "is_cpi_linked": row["is_cpi_linked"] == "1",
            "prepay_fee": float(row["prepay_fee"]),
            "label_he": row["label_he"],
        }
        for row in _read_csv("tracks.csv")
    }


def _rate_table() -> list[dict]:
    """Rows of data/rates.csv; an empty list when the file is missing (base rates are used)."""
    try:
        rows = _read_csv("rates.csv")
    except FileNotFoundError:
        return []
    return [{"track": r["track"], "ltv_max": float(r["ltv_max"]), "years_max": int(r["years_max"]),
             "annual_rate": float(r["annual_rate"])} for r in rows]


def track_rate(track: str, ltv: float, years: int, table: list[dict], base_rate: float) -> float:
    """Rate of `track` for this LTV and term: the first table row whose brackets contain both
    (smallest ltv_max, then smallest years_max). Falls back to the track's base rate."""
    rows = sorted((r for r in table if r["track"] == track and ltv <= r["ltv_max"] + 1e-9
                   and years <= r["years_max"]), key=lambda r: (r["ltv_max"], r["years_max"]))
    return rows[0]["annual_rate"] if rows else base_rate


def _growth() -> dict[str, dict]:
    return {row["occupation"]: {"annual_growth": float(row["annual_growth"]), "label_he": row["label_he"]}
            for row in _read_csv("income_growth.csv")}


def _occupation_options(table: dict) -> list[dict]:
    """The occupations the growth table knows, for the model to suggest the closest one."""
    return [{"occupation": occ, "label_he": row["label_he"]} for occ, row in table.items()]


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# ---------- math helpers ----------

def monthly_payment(principal: float, annual_rate: float, years: int) -> float:
    """Spitzer (annuity) monthly payment."""
    n = years * 12
    if annual_rate == 0:
        return principal / n
    r = annual_rate / 12
    return principal * r / (1 - (1 + r) ** -n)


def total_paid(principal: float, annual_rate: float, years: int, annual_cpi: float) -> float:
    """Total paid over the term; each payment k is indexed by (1 + annual_cpi)^(k/12)."""
    p = monthly_payment(principal, annual_rate, years)
    if annual_cpi == 0:
        return p * years * 12
    return sum(p * (1 + annual_cpi) ** (k / 12) for k in range(1, years * 12 + 1))


def remaining_balance(principal: float, annual_rate: float, years: int, after_years: int) -> float:
    """Balance left after `after_years` years of Spitzer payments."""
    n, k = years * 12, min(after_years, years) * 12
    if annual_rate == 0:
        return principal * (n - k) / n
    r = annual_rate / 12
    return principal * ((1 + r) ** n - (1 + r) ** k) / ((1 + r) ** n - 1)


def pti_mark(pti: float) -> str:
    if pti <= PTI_OK:
        return "ok"
    if pti <= PTI_MAX:
        return "warn"
    return "fail"


def absorption_points(pti_after_shock: float | None) -> int:
    """Points for the client's capacity to absorb a rate rise, computed from the data:
    PTI (with other loans) of the balanced alternative after the rate shock."""
    if pti_after_shock is None:
        return 0
    if pti_after_shock <= ABSORB_STRONG_PTI:
        return 2
    return 0 if pti_after_shock <= PTI_OK else -2


def risk_profile(profile: dict, income_outlook: str, early_repay_year,
                 pti_after_shock: float | None = None, stated_tolerance: str | None = None) -> dict:
    """Risk-profile points per factor and the preferred alternative (SPEC.md section 4).

    The client does not rate their own sensitivity: absorption capacity is computed from
    the data, and a preference counts only when the client stated it in plans_text (the
    model passes it as `stated_tolerance`)."""
    factors = [
        ("employment", "סוג העסקה",
         1 if profile.get("employment_type") == "salaried" else -1),
        ("seniority", "ותק של 3 שנים ומעלה",
         1 if (profile.get("seniority_years") or 0) >= 3 else 0),
        ("earners", "שני מפרנסים",
         1 if profile.get("earners") == 2 else 0),
        ("children", "3 ילדים ומעלה",
         -1 if (profile.get("children") or 0) >= 3 else 0),
        ("income_outlook", "צפי ההכנסה",
         {"down": -2, "stable": 0, "moderate_up": 1, "strong_up": 2}[income_outlook]),
        ("absorption", "יכולת ספיגה של עליית ריבית",
         absorption_points(pti_after_shock)),
        ("stated_tolerance", "רגישות לתנודות שהלקוח ציין",
         {"low": -1, "high": 1}.get(stated_tolerance, 0)),
    ]
    score = sum(points for _key, _label, points in factors)
    rank = 0 if score <= 0 else (1 if score <= 3 else 2)
    shifted = bool(early_repay_year) and early_repay_year <= EARLY_REPAY_SHIFT_YEARS and rank < 2
    if shifted:
        rank += 1
    return {
        "score": score,
        "pti_after_shock_balanced": pti_after_shock,
        "factors": [{"factor": k, "label_he": label, "points": p} for k, label, p in factors],
        "early_repay_shift": shifted,
        "preferred": ORDER[rank],
    }


# ---------- tool 1 ----------

def _normalize_name(name: str) -> str:
    return " ".join(str(name).split())


def find_clients_by_name(rows: list[dict], name: str) -> list[dict]:
    """Rows whose full_name matches `name`: exact full-name matches if there are any,
    otherwise rows that contain every word of `name` (e.g. a first name only)."""
    query = _normalize_name(name)
    exact = [r for r in rows if _normalize_name(r["full_name"]) == query]
    if exact:
        return exact
    words = query.split()
    return [r for r in rows if words and all(w in r["full_name"].split() for w in words)]


def get_client_profile(client_id: int | None = None, full_name: str | None = None) -> dict:
    """Return the client's questionnaire answers, by client_id or by full_name.

    By name: one match returns the profile; several matches return an error that asks to
    clarify, with the candidates (number, name, age, income, loan) so the advisor can choose.
    """
    by_name = client_id is None and isinstance(full_name, str) and full_name.strip() != ""
    if not by_name and (not _is_int(client_id) or client_id <= 0):
        return {"error": f"client_id must be a positive integer, got {client_id!r}"}
    try:
        rows = _read_csv("clients.csv")
    except OSError as e:
        return {"error": f"cannot read client data: {e}"}
    if by_name:
        matches = find_clients_by_name(rows, full_name)
        if not matches:
            return {"error": f"no client named '{_normalize_name(full_name)}'"}
        if len(matches) > 1:
            return {"error": (f"clarify: {len(matches)} clients match '{_normalize_name(full_name)}'. "
                              "Ask the advisor which one they meant."),
                    "candidates": [{"client_id": int(r["client_id"]), "full_name": r["full_name"],
                                    "age": int(r["age"]) if r["age"] else None,
                                    "net_income": int(r["net_income"]) if r["net_income"] else None,
                                    "loan_amount": int(r["loan_amount"]) if r["loan_amount"] else None}
                                   for r in matches]}
        row = matches[0]
    else:
        row = next((r for r in rows if r["client_id"] == str(client_id)), None)
    if row is None:
        return {"error": f"client {client_id} not found"}

    profile = {}
    missing = []
    for key, value in row.items():
        if key in INT_FIELDS:
            profile[key] = int(value) if value != "" else None
        else:
            profile[key] = value
        if value == "" and key not in OPTIONAL_FIELDS:
            missing.append(key)
    profile["goal_low_cpi"] = bool(profile.get("goal_low_cpi"))
    profile["monthly_obligations"] = profile.get("monthly_obligations") or 0
    growth = _growth()
    profile["occupation_known"] = profile["occupation"] in growth
    profile["occupation_he"] = growth.get(profile["occupation"], {}).get("label_he")
    profile["missing_fields"] = missing
    return profile


# ---------- tool 2 ----------

def project_income(client_id: int, years: int = 10, income_outlook: str | None = None,
                   occupation: str | None = None) -> dict:
    """Projected net monthly income for year 0..years.

    Growth = average of the occupation's growth and the income-outlook growth.
    `occupation` overrides the questionnaire's occupation (a key of the growth table), for a
    client whose occupation is not in the table once the advisor confirmed the closest field.
    """
    if not _is_int(years) or not 1 <= years <= MAX_YEARS:
        return {"error": f"years must be an integer between 1 and {MAX_YEARS}, got {years!r}"}
    if income_outlook is not None and income_outlook not in OUTLOOK_GROWTH:
        return {"error": f"income_outlook must be one of {list(OUTLOOK_GROWTH)}, got {income_outlook!r}"}
    profile = get_client_profile(client_id)
    if "error" in profile:
        return profile
    if profile["net_income"] is None:
        return {"error": f"client {client_id} has no net_income in the questionnaire"}
    table = _growth()
    if occupation is not None and occupation not in table:
        return {"error": f"occupation must be one of {list(table)}, got {occupation!r}",
                "known_occupations": _occupation_options(table)}
    occ = occupation or profile["occupation"]
    growth = table.get(occ)
    if growth is None:
        return {"error": f"occupation '{profile['occupation']}' is not in the income growth table; "
                         "ask the advisor which field it belongs to",
                "clarify": True, "known_occupations": _occupation_options(table)}
    outlook = income_outlook or profile.get("income_outlook") or "stable"
    if outlook not in OUTLOOK_GROWTH:
        outlook = "stable"
    g = (growth["annual_growth"] + OUTLOOK_GROWTH[outlook]) / 2
    incomes = [{"year": y, "net_income": round(profile["net_income"] * (1 + g) ** y)}
               for y in range(years + 1)]
    return {"client_id": client_id, "occupation": occ,
            "occupation_growth": growth["annual_growth"], "income_outlook": outlook,
            "annual_growth": round(g, 4), "incomes": incomes}


# ---------- tool 3 ----------

def _apply_cpi_cap(shares: dict, tracks: dict, cap) -> dict:
    """Move CPI-linked share above `cap` to fixed_unlinked (SPEC.md section 4)."""
    shares = dict(shares)
    linked = [t for t in shares if tracks[t]["is_cpi_linked"]]
    linked_total = sum(shares[t] for t in linked)
    if cap is None or linked_total <= cap:
        return shares
    factor = cap / linked_total
    for t in linked:
        moved = shares[t] * (1 - factor)
        shares[t] -= moved
        shares["fixed_unlinked"] += moved
    return shares


def _build_alternative(name, shares, tracks, loan, years, incomes,
                       rate_shock, early_repay_year, max_payment, obligations: int = 0) -> dict:
    income_now, income_5y = incomes[0], incomes[5]
    amounts = {t: round(loan * s) for t, s in shares.items()}
    amounts["fixed_unlinked"] += loan - sum(amounts.values())  # rounding remainder

    track_rows, pay_now, pay_shock, interest, fee = [], 0.0, 0.0, 0.0, 0.0
    for t, amount in amounts.items():
        if amount == 0:
            continue
        info = tracks[t]
        rate = info["annual_rate"]
        p = monthly_payment(amount, rate, years)
        ps = monthly_payment(amount, rate + rate_shock, years) if info["is_variable"] else p
        pay_now += p
        pay_shock += ps
        cpi = CPI_ASSUMPTION if info["is_cpi_linked"] else 0.0
        interest += total_paid(amount, rate, years, cpi) - amount
        if early_repay_year:
            fee += remaining_balance(amount, rate, years, early_repay_year) * info["prepay_fee"]
        track_rows.append({"track": t, "label_he": info["label_he"], "share": round(amount / loan, 4),
                           "amount": amount, "annual_rate": rate, "monthly_payment": round(p)})

    variable_share = sum(a for t, a in amounts.items() if tracks[t]["is_variable"]) / loan
    cpi_share = sum(a for t, a in amounts.items() if tracks[t]["is_cpi_linked"]) / loan
    payment_now = round(pay_now)
    # PTI counts the client's other monthly loan payments too (assumed constant over the term).
    pti_now = (pay_now + obligations) / income_now
    pti_5y = ((pay_now if years > 5 else 0.0) + obligations) / income_5y  # a loan of 5 years or less is repaid by then
    pti_shock = (pay_shock + obligations) / income_now
    return {
        "name": name,
        "label_he": ALT_LABELS_HE[name],
        "tracks": track_rows,
        "payment_now": payment_now,
        "payment_after_shock": round(pay_shock),
        "pti_now": round(pti_now, 4),
        "pti_in_5_years": round(pti_5y, 4),
        "pti_after_shock": round(pti_shock, 4),
        "pti_by_year": [{"year": y, "pti": round(((pay_now if y < years else 0.0) + obligations) / incomes[y], 4)}
                        for y in range(min(PTI_CHART_YEARS, years) + 1)],
        "total_interest": round(interest),
        "variable_share": round(variable_share, 4),
        "cpi_share": round(cpi_share, 4),
        "prepay_fee_estimate": round(fee),
        "meets_max_payment": max_payment is None or payment_now <= max_payment,
        "valid": pti_now <= PTI_MAX and variable_share <= VARIABLE_MAX + 1e-9,
        "criteria": {
            "payment_now": pti_mark(pti_now),
            "payment_in_5_years": pti_mark(pti_5y),
            "rate_rise": "ok" if pti_shock <= PTI_MAX else "fail",
            "total_cost": None,  # set after all alternatives are built
        },
    }


def _recommend(alternatives: list[dict], preferred: str) -> tuple[str | None, str | None]:
    """Candidate closest to the preferred alternative; tie -> more conservative."""
    base = [a for a in alternatives if a["valid"] and a["meets_max_payment"]]
    if not base:
        if not any(a["valid"] for a in alternatives):
            return None, "no alternative passes PTI <= 50%"
        return None, "no valid alternative meets the requested max monthly payment"
    resilient = [a for a in base if a["criteria"]["rate_rise"] == "ok"]
    candidates = resilient or base
    target = ORDER.index(preferred)
    best = min(candidates, key=lambda a: (abs(ORDER.index(a["name"]) - target), ORDER.index(a["name"])))
    return best["name"], None


def build_mix(client_id: int, loan_amount: int | None = None, years: int | None = None,
              max_payment: int | None = None, early_repay_year: int | None = None,
              max_cpi_share: float | None = None, income_outlook: str | None = None,
              rate_shock: float = 0.02, stated_tolerance: str | None = None,
              occupation: str | None = None) -> dict:
    """Build 3 mix alternatives, check the rules, compute the risk profile and recommend one.
    `occupation` overrides the questionnaire's occupation for the income growth (see project_income)."""
    profile = get_client_profile(client_id)
    if "error" in profile:
        return profile
    if profile["net_income"] is None:
        return {"error": f"client {client_id} has no net_income in the questionnaire"}

    loan = profile["loan_amount"] if loan_amount is None else loan_amount
    years = profile["goal_years"] if years is None else years
    max_payment = profile["goal_max_payment"] if max_payment is None else max_payment
    early_repay_year = profile["goal_early_repay_year"] if early_repay_year is None else early_repay_year
    if max_cpi_share is None and profile["goal_low_cpi"]:
        max_cpi_share = 0.0
    outlook = income_outlook or profile.get("income_outlook") or "stable"

    if not _is_int(loan) or loan <= 0:
        return {"error": f"loan_amount must be a positive integer, got {loan!r}"}
    if not _is_int(years) or not 1 <= years <= MAX_YEARS:
        return {"error": f"years must be between 1 and {MAX_YEARS} (Directive 329), got {years!r}"}
    if not isinstance(rate_shock, (int, float)) or not 0 <= rate_shock <= 0.10:
        return {"error": f"rate_shock must be between 0 and 0.10, got {rate_shock!r}"}
    if max_cpi_share is not None and not 0 <= max_cpi_share <= 1:
        return {"error": f"max_cpi_share must be between 0 and 1, got {max_cpi_share!r}"}
    if outlook not in OUTLOOK_GROWTH:
        return {"error": f"income_outlook must be one of {list(OUTLOOK_GROWTH)}, got {outlook!r}"}
    if stated_tolerance is not None and stated_tolerance not in TOLERANCES:
        return {"error": f"stated_tolerance must be one of {list(TOLERANCES)}, got {stated_tolerance!r}"}
    if early_repay_year is not None and (not _is_int(early_repay_year) or early_repay_year < 1):
        return {"error": f"early_repay_year must be a positive integer, got {early_repay_year!r}"}
    if early_repay_year is not None and early_repay_year >= years:
        return {"error": f"early_repay_year ({early_repay_year}) must be before the end of the loan "
                         f"({years} years)"}
    dwelling = profile.get("dwelling_type") or "sole"
    ltv_limit = LTV_LIMITS.get(dwelling, LTV_LIMITS["sole"])
    ltv = loan / profile["property_price"]
    if ltv > ltv_limit:
        return {"error": f"LTV is {ltv:.0%}, above the {ltv_limit:.0%} limit for a {dwelling} dwelling; "
                         f"no mix is allowed for this loan amount",
                "ltv": round(ltv, 4), "ltv_limit": ltv_limit}
    age = profile.get("age")
    age_at_end = age + years if age is not None else None
    if age_at_end is not None and age_at_end > MAX_AGE_AT_END:
        max_years = MAX_AGE_AT_END - age
        return {"error": f"the client would be {age_at_end} at the end of the loan, above the "
                         f"age-{MAX_AGE_AT_END} limit; the longest term allowed is {max_years} years",
                "age_at_end": age_at_end, "max_age_at_end": MAX_AGE_AT_END,
                "max_years": max(max_years, 0)}
    obligations = profile["monthly_obligations"]

    income = project_income(client_id, PTI_CHART_YEARS, outlook, occupation)
    if "error" in income:
        return income
    incomes = [row["net_income"] for row in income["incomes"]]

    tracks = _tracks()
    table = _rate_table()
    for t, info in tracks.items():  # rate for this client's LTV and term (data/rates.csv)
        info["annual_rate"] = track_rate(t, ltv, years, table, info["annual_rate"])
    alternatives = [
        _build_alternative(name, _apply_cpi_cap(shares, tracks, max_cpi_share), tracks, loan, years,
                           incomes, rate_shock, early_repay_year, max_payment, obligations)
        for name, shares in TEMPLATES.items()
    ]
    cheapest = min(alternatives, key=lambda a: a["total_interest"])["name"]
    for a in alternatives:
        a["criteria"]["total_cost"] = "ok" if a["name"] == cheapest else "fail"
        a["score"] = sum(v == "ok" for v in a["criteria"].values())

    balanced = next(a for a in alternatives if a["name"] == "balanced")
    profile_risk = risk_profile(profile, outlook, early_repay_year,
                                balanced["pti_after_shock"], stated_tolerance)
    recommended, reason = _recommend(alternatives, profile_risk["preferred"])

    return {
        "client_id": client_id,
        "full_name": profile.get("full_name", ""),
        "loan_amount": loan,
        "years": years,
        "ltv": round(ltv, 4),
        "dwelling_type": dwelling,
        "age_at_end": age_at_end,
        "monthly_obligations": obligations,
        "rates": {t: info["annual_rate"] for t, info in tracks.items()},
        "net_income_now": incomes[0],
        "net_income_in_5_years": incomes[5],
        "income_outlook": outlook,
        "occupation": income["occupation"],
        "rate_shock": rate_shock,
        "cpi_assumption": CPI_ASSUMPTION,
        "max_payment": max_payment,
        "early_repay_year": early_repay_year,
        "max_cpi_share": max_cpi_share,
        "stated_tolerance": stated_tolerance,
        "risk_profile": profile_risk,
        "alternatives": alternatives,
        "recommended": recommended,
        "reason": reason,
    }


# ---------- amortization schedule (used by the UI, not an agent tool) ----------

def amortization_schedule(alternative: dict, years: int) -> list[dict]:
    """Yearly Spitzer schedule of one build_mix alternative at today's rates, without CPI:
    payments, interest, principal and the balance left at the end of each year."""
    rows = []
    for y in range(1, years + 1):
        paid = interest = 0.0
        balance = 0.0
        for t in alternative["tracks"]:
            amount, rate = t["amount"], t["annual_rate"]
            start = remaining_balance(amount, rate, years, y - 1)
            end = remaining_balance(amount, rate, years, y)
            year_paid = monthly_payment(amount, rate, years) * 12
            paid += year_paid
            interest += year_paid - (start - end)
            balance += end
        rows.append({"year": y, "paid": round(paid), "interest": round(interest),
                     "principal": round(paid - interest), "balance": round(balance)})
    return rows


# ---------- tool 4 (write action: call only after the advisor confirms) ----------

def save_proposal(client_id: int, alternative: str, advisor_note: str,
                  analysis: dict | None = None) -> dict:
    """Append the advisor's decision to the proposals table (data/proposals.csv or Supabase).

    `analysis` is the build_mix result the advisor saw (the app passes it; the model cannot).
    Its recommendation is saved as is, so a re-run with default arguments cannot replace it.
    """
    if alternative not in TEMPLATES:
        return {"error": f"alternative must be one of {sorted(TEMPLATES)}, got {alternative!r}"}
    if not isinstance(advisor_note, str) or len(advisor_note) > NOTE_MAX_LEN:
        return {"error": f"advisor_note must be text of up to {NOTE_MAX_LEN} characters"}
    profile = get_client_profile(client_id)
    if "error" in profile:
        return profile
    if analysis is None:
        analysis = build_mix(client_id)
    elif analysis.get("client_id") != client_id:
        return {"error": f"הניתוח שהוצג הוא של לקוח {analysis.get('client_id')} ולא של {client_id}. "
                         "יש לנתח את הלקוח לפני השמירה."}
    if alternative not in {a["name"] for a in analysis.get("alternatives", [])}:
        return {"error": f"החלופה {alternative!r} לא הייתה חלק מהניתוח שהוצג."}
    recommended = analysis.get("recommended") or ""
    row = {"client_id": client_id, "alternative": alternative, "advisor_note": advisor_note,
           "recommended": recommended, "saved_at": datetime.now().isoformat(timespec="seconds")}
    try:
        storage.append_row(DATA_DIR, "proposals.csv", row)
    except OSError as e:
        return {"error": f"cannot save proposal: {e}"}
    return {"saved": True, **row}
