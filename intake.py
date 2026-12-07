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
    for field, allowed in (("income_outlook", OUTLOOKS), ("volatility_tolerance", TOLERANCES),
                           ("employment_type", EMPLOYMENT), ("dwelling_type", DWELLINGS)):
        if answers.get(field) not in allowed:
            problems.append(f"{field}: ערך לא חוקי")
    for field in ("goal_max_payment", "goal_early_repay_year"):
        value = answers.get(field)
        if value is not None and (not isinstance(value, int) or value <= 0):
            problems.append(f"{field}: מספר חיובי או ריק")
    if len(answers.get("plans_text", "")) > PLANS_MAX_LEN:
        problems.append(f"plans_text: עד {PLANS_MAX_LEN} תווים")
    return problems


def add_client(answers: dict) -> dict:
    """Validate and append a questionnaire to clients.csv with the next client_id."""
    problems = validate(answers)
    if problems:
        return {"error": "; ".join(problems)}
    fields = _fields()
    with open(tools.DATA_DIR / "clients.csv", encoding="utf-8") as f:
        ids = [int(r["client_id"]) for r in csv.DictReader(f)]
    row = dict(answers)
    row["client_id"] = max(ids, default=100) + 1
    row["loan_amount"] = row["property_price"] - row["equity"]
    row["goal_low_cpi"] = 1 if row.get("goal_low_cpi") else 0
    row["full_name"] = " ".join(str(row["full_name"]).split())
    row["plans_text"] = " ".join(str(row.get("plans_text", "")).split())  # one line in the CSV
    for field in ("goal_max_payment", "goal_early_repay_year"):
        if row.get(field) is None:
            row[field] = ""
    with open(tools.DATA_DIR / "clients.csv", "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writerow({k: row.get(k, "") for k in fields})
    return {"saved": True, "client_id": row["client_id"], "full_name": row["full_name"]}
