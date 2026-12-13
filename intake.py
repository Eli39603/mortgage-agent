"""New-client questionnaire: validation and saving (SPEC.md section 2).

Not an agent tool: the advisor fills the form in the UI and confirms with "אשר".
"""

import csv

import tools

OUTLOOKS = ("down", "stable", "moderate_up", "strong_up")
TOLERANCES = ("low", "medium", "high")
EMPLOYMENT = ("salaried", "self_employed")
DWELLINGS = ("sole", "replacement", "investment")
PLANS_MAX_LEN = 500
NAME_MAX_LEN = 60

RANGES = {  # field: (min, max)
    "age": (18, 80), "earners": (1, 2), "children": (0, 15), "seniority_years": (0, 50),
    "net_income": (1000, 300_000), "property_price": (100_000, 30_000_000),
    "equity": (0, 30_000_000), "goal_years": (1, 30),
}


def _fields() -> list[str]:
    with open(tools.DATA_DIR / "clients.csv", encoding="utf-8") as f:
        return next(csv.reader(f))


def validate(answers: dict) -> list[str]:
    """Return a list of problems in Hebrew; empty list means the answers are valid."""
    problems = []
    for field, (lo, hi) in RANGES.items():
        value = answers.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or not lo <= value <= hi:
            problems.append(f"{field}: מספר שלם בין {lo:,} ל-{hi:,}")
    if isinstance(answers.get("equity"), int) and isinstance(answers.get("property_price"), int) \
            and answers["equity"] >= answers["property_price"]:
        problems.append("equity: ההון העצמי חייב להיות קטן ממחיר הדירה")
    name = str(answers.get("full_name", "")).strip()
    if not name or len(name) > NAME_MAX_LEN:
        problems.append(f"full_name: שם מלא, עד {NAME_MAX_LEN} תווים")
    if not str(answers.get("occupation", "")).strip():
        problems.append("occupation: חסר עיסוק")
    if answers.get("volatility_tolerance") not in (None, "") + TOLERANCES:  # no longer asked
        problems.append("volatility_tolerance: ערך לא חוקי")
    for field, allowed in (("income_outlook", OUTLOOKS),
                           ("employment_type", EMPLOYMENT), ("dwelling_type", DWELLINGS)):
        if answers.get(field) not in allowed:
            problems.append(f"{field}: ערך לא חוקי")
    for field in ("goal_max_payment", "goal_early_repay_year"):
        value = answers.get(field)
        if value is not None and (not isinstance(value, int) or value <= 0):
            problems.append(f"{field}: מספר חיובי או ריק")
    obligations = answers.get("monthly_obligations", 0)
    if not isinstance(obligations, int) or isinstance(obligations, bool) or not 0 <= obligations <= 300_000:
        problems.append("monthly_obligations: מספר שלם בין 0 ל-300,000")
    elif isinstance(answers.get("net_income"), int) and obligations >= answers["net_income"]:
        problems.append("monthly_obligations: ההחזרים הקיימים חייבים להיות קטנים מההכנסה")
    if len(answers.get("plans_text", "")) > PLANS_MAX_LEN:
        problems.append(f"plans_text: עד {PLANS_MAX_LEN} תווים")
    return problems


def age_warning(answers: dict) -> str | None:
    """Warning (not an error) when the wished term ends after the bank's age limit:
    the questionnaire records the client's wish; build_mix enforces the limit."""
    age, years = answers.get("age"), answers.get("goal_years")
    if isinstance(age, int) and isinstance(years, int) and age + years > tools.MAX_AGE_AT_END:
        return (f"ההלוואה תסתיים בגיל {age + years}, מעל גיל {tools.MAX_AGE_AT_END}. "
                f"הניתוח יאפשר תקופה של עד {max(tools.MAX_AGE_AT_END - age, 0)} שנים.")
    return None


def _row(answers: dict, client_id: int) -> dict:
    row = dict(answers)
    row["client_id"] = client_id
    row["loan_amount"] = row["property_price"] - row["equity"]
    row["goal_low_cpi"] = 1 if row.get("goal_low_cpi") else 0
    row["full_name"] = " ".join(str(row["full_name"]).split())
    row["plans_text"] = " ".join(str(row.get("plans_text", "")).split())  # one line in the CSV
    for field in ("goal_max_payment", "goal_early_repay_year", "volatility_tolerance"):
        if row.get(field) is None:
            row[field] = ""
    row["monthly_obligations"] = row.get("monthly_obligations") or 0
    return row


def add_client(answers: dict) -> dict:
    """Validate and append a questionnaire to clients.csv with the next client_id."""
    problems = validate(answers)
    if problems:
        return {"error": "; ".join(problems)}
    fields = _fields()
    with open(tools.DATA_DIR / "clients.csv", encoding="utf-8") as f:
        ids = [int(r["client_id"]) for r in csv.DictReader(f)]
    row = _row(answers, max(ids, default=100) + 1)
    with open(tools.DATA_DIR / "clients.csv", "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writerow({k: row.get(k, "") for k in fields})
    return {"saved": True, "client_id": row["client_id"], "full_name": row["full_name"]}


def update_client(client_id: int, answers: dict) -> dict:
    """Validate and replace one client's questionnaire in clients.csv (same client_id)."""
    problems = validate(answers)
    if problems:
        return {"error": "; ".join(problems)}
    path = tools.DATA_DIR / "clients.csv"
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    index = next((i for i, r in enumerate(rows) if r["client_id"] == str(client_id)), None)
    if index is None:
        return {"error": f"client {client_id} not found"}
    row = _row(answers, client_id)
    rows[index] = {k: row.get(k, "") for k in fields}
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return {"saved": True, "client_id": client_id, "full_name": row["full_name"]}


def proposals_for(client_id: int) -> list[dict]:
    """Saved advisor decisions for one client, newest first."""
    try:
        with open(tools.DATA_DIR / "proposals.csv", encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["client_id"] == str(client_id)]
    except OSError:
        return []
    return sorted(rows, key=lambda r: r["saved_at"], reverse=True)


RATE_MAX = 0.20


def save_rates(rows: list[dict]) -> dict:
    """Validate and rewrite data/rates.csv (the advisor confirms in the UI first).
    Only the rates change: tracks and brackets must stay the ones already in the file."""
    current = tools._rate_table()
    keys = [(r["track"], r["ltv_max"], r["years_max"]) for r in current]
    if [(r.get("track"), r.get("ltv_max"), r.get("years_max")) for r in rows] != keys:
        return {"error": "מבנה הטבלה השתנה: אפשר לעדכן רק את הריביות"}
    bad = [r for r in rows if not isinstance(r.get("annual_rate"), (int, float))
           or isinstance(r.get("annual_rate"), bool) or not 0 < r["annual_rate"] <= RATE_MAX]
    if bad:
        return {"error": f"ריבית חייבת להיות בין 0 ל-{RATE_MAX:.0%}"}
    with open(tools.DATA_DIR / "rates.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["track", "ltv_max", "years_max", "annual_rate"])
        writer.writerows([r["track"], r["ltv_max"], r["years_max"], round(r["annual_rate"], 4)] for r in rows)
    return {"saved": True, "rows": len(rows)}
