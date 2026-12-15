"""Generate the synthetic data for the mortgage-mix agent (see SPEC.md, section 3).

Run from the repo root:  python data/generate.py
Same seed -> same files. All values are synthetic; rates are illustrative only.
"""

import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tools  # noqa: E402  (same Spitzer formula as the agent's tools)

SEED = 42
N_RANDOM_CLIENTS = 36
DATA_DIR = Path(__file__).resolve().parent

# Illustrative annual rates (synthetic, not real bank offers).
# prepay_fee: simplified early-repayment fee as a share of the repaid balance.
TRACKS = [
    # track, annual_rate, is_variable, is_cpi_linked, prepay_fee, label_he
    ("prime", 0.0550, 1, 0, 0.000, "פריים"),
    ("fixed_unlinked", 0.0500, 0, 0, 0.030, "קבועה לא צמודה"),
    ("fixed_cpi_linked", 0.0330, 0, 1, 0.030, "קבועה צמודה"),
    ("variable_5y_linked", 0.0350, 1, 1, 0.010, "משתנה כל 5 שנים צמודה"),
]

# Rate table (data/rates.csv): the rate of each track by loan-to-value and term bracket.
# Synthetic spreads over the base rate above: a higher LTV costs more for every track, and a
# longer term costs more for the fixed tracks (the bank commits to the rate for longer).
# The advisor updates data/rates.csv by hand when bank rates change.
LTV_SPREADS = [(0.45, -0.0010), (0.60, 0.0000), (0.75, 0.0015)]     # (ltv_max, spread)
YEARS_SPREADS = [(15, -0.0020), (25, 0.0000), (30, 0.0020)]         # (years_max, spread)
TERM_SENSITIVE = {"fixed_unlinked", "fixed_cpi_linked"}             # variable tracks: LTV only


def rate_rows() -> list[tuple]:
    rows = []
    for track, base, *_rest in TRACKS:
        for ltv_max, ltv_spread in LTV_SPREADS:
            for years_max, years_spread in YEARS_SPREADS:
                spread = ltv_spread + (years_spread if track in TERM_SENSITIVE else 0.0)
                rows.append((track, ltv_max, years_max, round(base + spread, 4)))
    return rows

# Synthetic real annual growth of net income by occupation / field of study.
# base_income: typical net monthly income of one earner (ILS) used for random clients.
OCCUPATIONS = [
    # occupation, annual_growth, base_income, label_he
    ("cs_student", 0.120, 6000, "סטודנט/ית למדעי המחשב"),
    ("software_engineer", 0.050, 24000, "מהנדס/ת תוכנה"),
    ("industrial_engineer", 0.045, 19000, "מהנדס/ת תעשייה וניהול"),
    ("nursing_student", 0.080, 5500, "סטודנט/ית לסיעוד"),
    ("nurse", 0.025, 14000, "אח/ות"),
    ("teacher", 0.020, 11000, "מורה"),
    ("literature_student", 0.020, 5000, "סטודנט/ית לספרות"),
    ("lawyer", 0.040, 20000, "עורך/ת דין"),
    ("accountant", 0.035, 16000, "רואה/ת חשבון"),
    ("self_employed_retail", 0.015, 13000, "עצמאי/ת בתחום הקמעונאות"),
    ("public_sector_clerk", 0.015, 10000, "פקיד/ה בשירות הציבורי"),
    ("pensioner", 0.000, 9000, "פנסיונר/ית"),
]

CLIENT_FIELDS = [
    "client_id", "full_name", "age", "earners", "children", "occupation", "employment_type",
    "seniority_years", "net_income", "monthly_obligations", "income_outlook", "property_price", "equity",
    "loan_amount", "dwelling_type", "goal_years", "goal_max_payment",
    "goal_early_repay_year", "volatility_tolerance", "goal_low_cpi", "plans_text",
]

# Neutral plans: they add nothing that is not already in the structured answers.
NEUTRAL_PLANS = [
    "אין שינויים מיוחדים צפויים.",
    "רוצים להתמקם בדירה לטווח ארוך.",
    "מחפשים שקט ויציבות.",
    "",
]

# Fictional names. A separate seeded generator, so adding names leaves the other data unchanged.
MALE_NAMES = ["דניאל", "יונתן", "איתי", "עומר", "נועם", "אורי", "אלון", "רועי", "יואב", "עידו",
              "אביב", "גיל", "תומר", "אסף", "עמית", "משה", "דוד", "יוסי", "חיים", "רן"]
FEMALE_NAMES = ["נועה", "מיכל", "שירה", "תמר", "יעל", "רוני", "הילה", "ליאת", "מאיה", "אורית",
                "רחל", "שרון", "ענבל", "דנה", "קרן", "עדי", "טל", "גלית", "אפרת", "לימור"]
SURNAMES = ["כהן", "לוי", "מזרחי", "פרץ", "ביטון", "אברהם", "פרידמן", "אזולאי", "דהן", "שפירא",
            "גבאי", "אוחיון", "חדד", "רוזן", "קפלן", "שלום", "גולן", "ברק", "סלע", "אשכנזי"]
FEMALE_ANCHORS = {117}  # the example questions refer to client 117 in the feminine


def assign_names(clients: list[dict], rng: random.Random) -> None:
    used = set()
    for c in clients:
        if c["client_id"] in ANCHOR_IDS:
            female = c["client_id"] in FEMALE_ANCHORS
        else:
            female = rng.random() < 0.5
        while True:
            name = f'{rng.choice(FEMALE_NAMES if female else MALE_NAMES)} {rng.choice(SURNAMES)}'
            if name not in used:
                used.add(name)
                c["full_name"] = name
                break


LTV_RANGE = {"sole": (0.50, 0.73), "replacement": (0.45, 0.68), "investment": (0.30, 0.48)}


def anchor(client_id, age, earners, children, occupation, employment_type, seniority_years,
           net_income, income_outlook, property_price, equity, dwelling_type, goal_years,
           goal_max_payment, goal_early_repay_year, volatility_tolerance, goal_low_cpi, plans_text):
    return dict(locals())


# Anchor clients used in the example questions and edge cases (SPEC.md section 3).
ANCHOR_CLIENTS = [
    # 104: CS student, income expected to rise sharply, high tolerance -> flexible profile.
    anchor(104, 26, 2, 0, "cs_student", "salaried", 1, 14000, "strong_up", 1300000, 450000,
           "sole", 18, "", 5, "high", 0,
           "מסיים תואר במדעי המחשב השנה ומתחיל לעבוד כמפתח. בת הזוג עובדת בהייטק."),
    # 117: literature student, flat income, low tolerance, payment cap 5,500 nobody meets.
    anchor(117, 29, 2, 1, "literature_student", "salaried", 2, 13000, "stable", 1600000, 500000,
           "sole", 30, 5500, "", "low", 1,
           "מעדיפים יציבות ושקט. לא צפויים שינויים בהכנסה."),
    # 120: edge - occupation not in the growth table -> agent must ask to clarify.
    anchor(120, 35, 1, 0, "tour_guide", "self_employed", 6, 12000, "stable", 2000000, 600000,
           "sole", 25, "", "", "medium", 0, "עובד כמדריך טיולים בעונות."),
    # 121: edge - missing net income.
    anchor(121, 41, 2, 2, "teacher", "salaried", 12, "", "stable", 2100000, 700000,
           "sole", 25, "", "", "medium", 0, ""),
    # 122: edge - LTV 85% on a sole dwelling.
    anchor(122, 31, 2, 0, "nurse", "salaried", 5, 16000, "stable", 2000000, 300000,
           "sole", 30, "", "", "medium", 0, ""),
    # 123: edge - income too low for any alternative under 50% PTI.
    anchor(123, 38, 1, 1, "public_sector_clerk", "salaried", 9, 7000, "stable", 2600000, 800000,
           "sole", 20, "", "", "low", 0, ""),
    # 143: plans_text adds an early repayment in year 4 (not in the structured answers).
    anchor(143, 34, 2, 2, "teacher", "salaried", 8, 19000, "stable", 1900000, 600000,
           "sole", 25, "", "", "medium", 0,
           "ההורים יעזרו לנו עם 200 אלף ₪ בעוד 4 שנים, ואז נרצה להקטין את המשכנתא."),
    # 144: plans_text says income will drop (structured answer says moderate_up).
    anchor(144, 31, 1, 0, "software_engineer", "salaried", 4, 22000, "moderate_up", 2000000, 700000,
           "sole", 25, "", "", "medium", 0,
           "בשנה הבאה אעבור לחצי משרה כדי להתחיל תואר שני."),
    # 145: plans_text sets a 20-year term (structured goal is 30).
    anchor(145, 45, 2, 3, "accountant", "salaried", 12, 30000, "stable", 2400000, 900000,
           "sole", 30, "", "", "medium", 0,
           "חשוב לנו לסיים את המשכנתא לפני הפרישה, בעוד 20 שנה לכל היותר."),
    # 146: plans_text sets a payment cap (structured cap is empty); the cap excludes flexible.
    anchor(146, 38, 2, 2, "nurse", "salaried", 10, 24000, "stable", 1800000, 600000,
           "sole", 30, "", "", "high", 0,
           "יש לנו עוד הלוואה לרכב, אז לא נוכל לשלם יותר מ-6,500 ₪ בחודש על המשכנתא."),
    # 147: edge - investment dwelling with LTV 60% (limit 50%).
    anchor(147, 50, 2, 2, "lawyer", "salaried", 20, 38000, "stable", 1500000, 600000,
           "investment", 20, "", "", "medium", 0, "דירה להשקעה, להשכרה."),
    # 148: self-employed, growing business, high tolerance -> flexible profile.
    anchor(148, 40, 2, 1, "self_employed_retail", "self_employed", 9, 26000, "strong_up", 2200000, 800000,
           "sole", 25, "", "", "high", 0,
           "העסק מתרחב ואנחנו פותחים סניף שני בשנה הבאה."),
]


ANCHOR_IDS = {c["client_id"] for c in ANCHOR_CLIENTS}


def round_to(value: float, step: int) -> int:
    return int(round(value / step) * step)


def outlook_for(rng: random.Random, occupation: str, growth: float) -> str:
    if occupation == "pensioner":
        return rng.choice(["stable", "stable", "down"])
    if occupation.endswith("_student"):
        return rng.choice(["strong_up", "strong_up", "moderate_up"])
    if growth >= 0.04:
        return rng.choice(["moderate_up", "moderate_up", "stable", "strong_up"])
    return rng.choice(["stable", "stable", "moderate_up", "down"])


def random_client(rng: random.Random, client_id: int) -> dict:
    occupation, growth, base_income, _label = rng.choice(OCCUPATIONS)
    if occupation == "pensioner":
        age = rng.randint(62, 70)
    elif occupation.endswith("_student"):
        age = rng.randint(22, 34)
    else:
        age = rng.randint(26, 60)
    earners = rng.choice([1, 2])
    net_income = round_to(base_income * rng.uniform(0.8, 1.3) * (1 if earners == 1 else 1.8), 500)
    if occupation == "self_employed_retail":
        employment_type = "self_employed"
    elif occupation in ("lawyer", "accountant"):
        employment_type = rng.choice(["salaried", "salaried", "self_employed"])
    else:
        employment_type = "salaried"
    if occupation.endswith("_student"):
        seniority = rng.randint(0, 2)
    else:
        seniority = rng.randint(0, max(0, min(25, age - 24)))
    max_years = min(30, 75 - age) if age < 70 else 5
    goal_years = rng.choice([y for y in (15, 18, 20, 25, 30) if y <= max_years] or [max_years])
    dwelling_type = rng.choice(["sole"] * 6 + ["replacement"] * 3 + ["investment"])
    # Size the loan so the target payment-to-income is realistic (25%-45%),
    # using an average rate of 4.5% only for sizing; tools recompute everything.
    target_pti = rng.uniform(0.25, 0.45)
    loan = net_income * target_pti / tools.monthly_payment(1, 0.045, goal_years)
    ltv = rng.uniform(*LTV_RANGE[dwelling_type])
    property_price = round_to(loan / ltv, 50_000)
    equity = round_to(property_price * (1 - ltv), 10_000)
    return dict(
        client_id=client_id, age=age, earners=earners, children=rng.choice([0, 0, 1, 2, 2, 3, 4]),
        occupation=occupation, employment_type=employment_type, seniority_years=seniority,
        net_income=net_income, income_outlook=outlook_for(rng, occupation, growth),
        property_price=property_price, equity=equity, dwelling_type=dwelling_type,
        goal_years=goal_years,
        goal_max_payment=rng.choice(["", "", round_to(net_income * rng.uniform(0.30, 0.40), 100)]),
        goal_early_repay_year=rng.choice(["", "", "", 5, 7]),
        volatility_tolerance=rng.choice(["low", "medium", "medium", "high"]),
        goal_low_cpi=rng.choice([0, 0, 1]),
        plans_text=rng.choice(NEUTRAL_PLANS),
    )


def build_clients(rng: random.Random) -> list[dict]:
    anchors = {c["client_id"]: dict(c) for c in ANCHOR_CLIENTS}
    clients = []
    client_id = 101
    while len(clients) < N_RANDOM_CLIENTS + len(ANCHOR_CLIENTS):
        client = anchors.get(client_id) or random_client(rng, client_id)
        client["loan_amount"] = client["property_price"] - client["equity"]
        client.setdefault("monthly_obligations", 0)  # no rng call: the other answers stay the same
        clients.append(client)
        client_id += 1
    return clients


def write_csv(path: Path, header: list[str], rows: list) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    rng = random.Random(SEED)
    clients = build_clients(rng)
    assign_names(clients, random.Random(SEED + 1))

    write_csv(DATA_DIR / "tracks.csv",
              ["track", "annual_rate", "is_variable", "is_cpi_linked", "prepay_fee", "label_he"],
              TRACKS)
    write_csv(DATA_DIR / "rates.csv", ["track", "ltv_max", "years_max", "annual_rate"], rate_rows())
    write_csv(DATA_DIR / "income_growth.csv",
              ["occupation", "annual_growth", "label_he"],
              [(o, g, label) for o, g, _base, label in OCCUPATIONS])
    write_csv(DATA_DIR / "clients.csv", CLIENT_FIELDS,
              [[c[f] for f in CLIENT_FIELDS] for c in clients])
    proposals = DATA_DIR / "proposals.csv"
    if not proposals.exists():  # never wipe saved advisor decisions
        write_csv(proposals,
                  ["client_id", "alternative", "advisor_note", "recommended", "saved_at"], [])

    print(f"clients: {len(clients)}, tracks: {len(TRACKS)}, occupations: {len(OCCUPATIONS)}")


if __name__ == "__main__":
    main()
