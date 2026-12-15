"""Copy the local synthetic data (data/clients.csv, proposals.csv, rates.csv) to Supabase.

Run once after supabase/schema.sql, with STORAGE=supabase, SUPABASE_URL and SUPABASE_KEY
in .env:   python supabase/seed.py
Existing rows with the same key are updated; nothing is deleted.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent    # noqa: E402,F401  (loads .env)
import storage  # noqa: E402
import tools    # noqa: E402


def local_rows(name: str) -> list[dict]:
    import csv
    with open(tools.DATA_DIR / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> None:
    if not storage.remote_enabled():
        sys.exit("Set STORAGE=supabase, SUPABASE_URL and SUPABASE_KEY in .env first.")
    for name in ("clients.csv", "rates.csv"):   # clients first: proposals reference them
        rows = local_rows(name)
        storage.replace_rows(tools.DATA_DIR, name, rows)
        print(f"{name}: {len(rows)} rows")
    existing = {(r["client_id"], r["saved_at"]) for r in storage.read_rows(tools.DATA_DIR, "proposals.csv")}
    new = [r for r in local_rows("proposals.csv") if (r["client_id"], r["saved_at"]) not in existing]
    for r in new:
        storage.append_row(tools.DATA_DIR, "proposals.csv", r)
    print(f"proposals.csv: {len(new)} new rows")


if __name__ == "__main__":
    main()
