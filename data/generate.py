"""Generate the synthetic data for the mortgage-mix agent (see SPEC.md, section 3).

Run from the repo root:  python data/generate.py
Same seed -> same files. All values are synthetic; rates are illustrative only.
"""

import csv
import random
from pathlib import Path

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

# Synthetic real annual growth of net income by occupation / field of study.
# base_income: typical net monthly income (ILS) used for random clients.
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
    "client_id", "age", "occupation", "net_income", "equity", "property_price",
    "loan_amount", "goal_years", "goal_max_payment", "goal_early_repay_year",
    "goal_low_cpi",
]

# Anchor clients used in the example questions and edge cases (SPEC.md section 3).
ANCHOR_CLIENTS = [
    # 104: CS student (household income), high growth; wants to finish in 18 years.
    dict(client_id=104, age=26, occupation="cs_student", net_income=14000,
         equity=450000, property_price=1300000, goal_years=18,
         goal_max_payment="", goal_early_repay_year=5, goal_low_cpi=0),
    # 117: literature student, low and flat income; payment cap 5,500.
    dict(client_id=117, age=29, occupation="literature_student", net_income=13000,
         equity=500000, property_price=1600000, goal_years=30,
         goal_max_payment=5500, goal_early_repay_year="", goal_low_cpi=1),
    # 120: edge - occupation not in the growth table -> agent must ask to clarify.
    dict(client_id=120, age=35, occupation="tour_guide", net_income=12000,
         equity=600000, property_price=2000000, goal_years=25,
         goal_max_payment="", goal_early_repay_year="", goal_low_cpi=0),
    # 121: edge - missing net income.
    dict(client_id=121, age=41, occupation="teacher", net_income="",
         equity=700000, property_price=2100000, goal_years=25,
         goal_max_payment="", goal_early_repay_year="", goal_low_cpi=0),
    # 122: edge - LTV above 75% (equity only 15%).
    dict(client_id=122, age=31, occupation="nurse", net_income=16000,
         equity=300000, property_price=2000000, goal_years=30,
         goal_max_payment="", goal_early_repay_year="", goal_low_cpi=0),
    # 123: edge - income too low for any alternative under 50% PTI.
    dict(client_id=123, age=38, occupation="public_sector_clerk", net_income=7000,
         equity=800000, property_price=2600000, goal_years=20,
         goal_max_payment="", goal_early_repay_year="", goal_low_cpi=0),
]


def round_to(value: float, step: int) -> int:
    return int(round(value / step) * step)


def annuity_factor(annual_rate: float, years: int) -> float:
    """Monthly payment per 1 ILS of loan (Spitzer)."""
    r, n = annual_rate / 12, years * 12
    return r / (1 - (1 + r) ** -n)


def random_client(rng: random.Random, client_id: int) -> dict:
    occupation, _growth, base_income, _label = rng.choice(OCCUPATIONS)
    if occupation == "pensioner":
        age = rng.randint(62, 70)
    elif occupation.endswith("_student"):
        age = rng.randint(22, 34)
    else:
        age = rng.randint(26, 60)
    # Household income: a single earner or a couple.
    net_income = round_to(base_income * rng.uniform(0.8, 1.3) * rng.choice([1, 1.8]), 500)
    max_years = min(30, 75 - age) if age < 70 else 5
    goal_years = rng.choice([y for y in (15, 18, 20, 25, 30) if y <= max_years] or [max_years])
    # Size the loan so the target payment-to-income is realistic (25%-45%),
    # using an average rate of 4.5% only for sizing; tools recompute everything.
    target_pti = rng.uniform(0.25, 0.45)
    loan = net_income * target_pti / annuity_factor(0.045, goal_years)
    ltv = rng.uniform(0.50, 0.73)
    property_price = round_to(loan / ltv, 50_000)
    equity = round_to(property_price * (1 - ltv), 10_000)
    goal_max_payment = rng.choice(["", "", round_to(net_income * rng.uniform(0.30, 0.40), 100)])
    goal_early_repay_year = rng.choice(["", "", "", 5, 7])
    goal_low_cpi = rng.choice([0, 0, 1])
    return dict(client_id=client_id, age=age, occupation=occupation,
                net_income=net_income, equity=equity, property_price=property_price,
                goal_years=goal_years, goal_max_payment=goal_max_payment,
                goal_early_repay_year=goal_early_repay_year, goal_low_cpi=goal_low_cpi)


def build_clients(rng: random.Random) -> list[dict]:
    anchors = {c["client_id"]: c for c in ANCHOR_CLIENTS}
    clients = []
    client_id = 101
    while len(clients) < N_RANDOM_CLIENTS + len(ANCHOR_CLIENTS):
        client = anchors.get(client_id) or random_client(rng, client_id)
        client["loan_amount"] = client["property_price"] - client["equity"]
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

    write_csv(DATA_DIR / "tracks.csv",
              ["track", "annual_rate", "is_variable", "is_cpi_linked", "prepay_fee", "label_he"],
              TRACKS)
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
