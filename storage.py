"""Where the data lives.

Default: the CSV files in data/ (tests, evaluation and data/generate.py always use them).
With STORAGE=supabase plus SUPABASE_URL and SUPABASE_KEY (the live app, from Streamlit
Secrets), the three tables the advisor changes - clients, proposals, rates - are read from
and written to Supabase, so they survive app restarts. tracks.csv and income_growth.csv
never change at run time and stay local.

Rows are returned as CSV-like dicts of strings ("" for empty), so the rest of the code
parses them the same way whatever the backend. Supabase is reached through its REST API
(PostgREST) with the standard library, so there is no extra dependency.
"""

import csv
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# CSV file -> (Supabase table, primary key columns, order-by column)
REMOTE_TABLES = {
    "clients.csv": ("clients", ("client_id",), "client_id"),
    "proposals.csv": ("proposals", ("id",), "id"),
    "rates.csv": ("rates", ("track", "ltv_max", "years_max"), "track,ltv_max,years_max"),
}
CACHE_SECONDS = 30   # remote reads are cached; a write clears the cache
TIMEOUT = 15

_cache: dict[str, tuple[float, list[dict]]] = {}
_writes = 0


class StorageError(OSError):
    """The data store cannot be reached or refused the request (an OSError, like a CSV failure)."""


def remote_enabled() -> bool:
    return (os.getenv("STORAGE", "").lower() == "supabase"
            and bool(os.getenv("SUPABASE_URL")) and bool(os.getenv("SUPABASE_KEY")))


def is_remote(name: str) -> bool:
    return name in REMOTE_TABLES and remote_enabled()


# ---------- public API ----------

def read_rows(data_dir: Path, name: str) -> list[dict]:
    """All rows of a table, as dicts of strings."""
    if not is_remote(name):
        with open(data_dir / name, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    cached = _cache.get(name)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return [dict(r) for r in cached[1]]
    table, _keys, order = REMOTE_TABLES[name]
    rows = _request("GET", f"{table}?select=*&order={order}")
    fields = fields_of(data_dir, name)
    rows = [{k: _to_text(r.get(k)) for k in fields} for r in rows]
    _cache[name] = (time.monotonic(), rows)
    return [dict(r) for r in rows]


def fields_of(data_dir: Path, name: str) -> list[str]:
    """Column order: the header of the local CSV (same columns as the Supabase table)."""
    with open(data_dir / name, encoding="utf-8") as f:
        return next(csv.reader(f))


def append_row(data_dir: Path, name: str, row: dict) -> None:
    """Add one row (a new client, a saved proposal)."""
    fields = fields_of(data_dir, name)
    if is_remote(name):
        table = REMOTE_TABLES[name][0]
        _request("POST", table, [{k: _to_db(row.get(k, "")) for k in fields}])
        _changed(name)
        return
    with open(data_dir / name, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writerow({k: row.get(k, "") for k in fields})
    _changed(name)


def replace_rows(data_dir: Path, name: str, rows: list[dict]) -> None:
    """Write the whole table back (an edited client, the edited rate table). The callers keep
    the same keys, so on Supabase an upsert by primary key is enough."""
    fields = fields_of(data_dir, name)
    if is_remote(name):
        table, keys, _order = REMOTE_TABLES[name]
        query = f"{table}?on_conflict={urllib.parse.quote(','.join(keys))}"
        _request("POST", query, [{k: _to_db(r.get(k, "")) for k in fields} for r in rows],
                 prefer="resolution=merge-duplicates,return=minimal")
        _changed(name)
        return
    with open(data_dir / name, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows({k: r.get(k, "") for k in fields} for r in rows)
    _changed(name)


def version(data_dir: Path, names: tuple[str, ...]) -> tuple:
    """Changes when the data may have changed, so cached views (the dashboard) are rebuilt."""
    if any(is_remote(n) for n in names):
        return (_writes, int(time.time() // CACHE_SECONDS))
    return tuple((data_dir / n).stat().st_mtime if (data_dir / n).exists() else 0 for n in names)


# ---------- helpers ----------

def _changed(name: str) -> None:
    global _writes
    _writes += 1
    _cache.pop(name, None)


def _to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


def _to_db(value):
    """CSV text -> JSON value for Supabase: empty -> null, numbers stay as they are."""
    if value is None or value == "":
        return None
    return value


def _request(method: str, path: str, body=None, prefer: str = "return=minimal"):
    url = os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/" + path
    key = os.environ["SUPABASE_KEY"]
    headers = {"apikey": key, "Authorization": f"Bearer {key}", "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
        headers["Prefer"] = prefer
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:   # the message never includes the key
        raise StorageError(f"Supabase {method} {path.split('?')[0]}: HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise StorageError(f"Supabase is not reachable: {getattr(e, 'reason', e)}") from None
    return json.loads(raw) if raw else []
