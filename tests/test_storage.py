"""Tests for storage.py: the CSV backend (default) and the Supabase backend against an
in-memory fake of its REST API - no network, no key."""

import json
import urllib.parse

import pytest

import intake
import storage
import tools


class FakeSupabase:
    """Minimal PostgREST: GET table, POST insert, POST upsert (on_conflict)."""

    KEYS = {"clients": ("client_id",), "rates": ("track", "ltv_max", "years_max"), "proposals": ("id",)}

    def __init__(self):
        self.tables = {"clients": [], "proposals": [], "rates": []}
        self.calls = []

    def request(self, method, path, body=None, prefer="return=minimal"):
        self.calls.append((method, path))
        table, _, query = path.partition("?")
        params = urllib.parse.parse_qs(query)
        if method == "GET":
            return json.loads(json.dumps(self.tables[table]))
        rows = json.loads(json.dumps(body))
        if "on_conflict" in params:
            keys = self.KEYS[table]
            for r in rows:
                old = next((o for o in self.tables[table] if all(str(o[k]) == str(r[k]) for k in keys)), None)
                if old:
                    old.update(r)
                else:
                    self.tables[table].append(r)
        else:
            for r in rows:
                if table == "proposals":
                    r["id"] = len(self.tables[table]) + 1
                self.tables[table].append(r)
        return []


@pytest.fixture
def remote(tmp_path, monkeypatch):
    for name in ("clients.csv", "proposals.csv", "rates.csv", "tracks.csv", "income_growth.csv"):
        (tmp_path / name).write_bytes((tools.DATA_DIR / name).read_bytes())
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)
    monkeypatch.setenv("STORAGE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_KEY", "test-key")
    fake = FakeSupabase()
    monkeypatch.setattr(storage, "_request", fake.request)
    storage._cache.clear()
    # seed the fake from the local CSVs, as supabase/seed.py does
    for name in ("clients.csv", "rates.csv"):
        monkeypatch.setenv("STORAGE", "")
        rows = storage.read_rows(tmp_path, name)
        monkeypatch.setenv("STORAGE", "supabase")
        storage.replace_rows(tmp_path, name, rows)
    return fake


def test_local_is_default_without_storage_setting():
    assert storage.remote_enabled() is False
    assert not storage.is_remote("clients.csv")


def test_reference_tables_never_remote(remote):
    assert storage.is_remote("clients.csv") and not storage.is_remote("tracks.csv")


def test_remote_profile_and_mix_match_local(remote, monkeypatch):
    remote_mix = tools.build_mix(104)
    monkeypatch.setenv("STORAGE", "")
    local_mix = tools.build_mix(104)
    assert remote_mix["recommended"] == local_mix["recommended"]
    assert remote_mix["alternatives"] == local_mix["alternatives"]


def test_remote_empty_values_read_as_empty_strings(remote):
    row = next(r for r in remote.tables["clients"] if r["client_id"] == "121")
    assert row["net_income"] is None                      # stored as null
    assert tools.get_client_profile(121)["net_income"] is None   # read back like the CSV


def test_remote_add_and_update_client(remote, tmp_path):
    from tests.test_intake import answers
    saved = intake.add_client(answers())
    cid = saved["client_id"]
    assert any(str(r["client_id"]) == str(cid) for r in remote.tables["clients"])
    assert tools.get_client_profile(cid)["full_name"] == "ישראל ישראלי"
    intake.update_client(cid, answers(full_name="ישראל כהן"))
    assert tools.get_client_profile(cid)["full_name"] == "ישראל כהן"
    assert (tmp_path / "clients.csv").read_text(encoding="utf-8").count("ישראל") == 0   # CSV untouched


def test_remote_save_proposal_and_history(remote):
    r = tools.save_proposal(104, "balanced", "הערה")
    assert r["saved"] is True and len(remote.tables["proposals"]) == 1
    assert intake.proposals_for(104)[0]["alternative"] == "balanced"


def test_remote_save_rates(remote):
    table = tools._rate_table()
    table[0]["annual_rate"] = 0.061
    assert intake.save_rates(table)["saved"] is True
    assert tools._rate_table()[0]["annual_rate"] == 0.061


def test_remote_reads_are_cached_until_a_write(remote):
    tools.get_client_profile(104)
    tools.get_client_profile(105)
    gets = [c for c in remote.calls if c == ("GET", "clients?select=*&order=client_id")]
    assert len(gets) == 1
    tools.save_proposal(104, "balanced", "")
    v1 = storage.version(tools.DATA_DIR, ("clients.csv",))
    tools.save_proposal(104, "balanced", "")
    assert storage.version(tools.DATA_DIR, ("clients.csv",)) != v1


def test_remote_failure_is_a_clear_error(remote, monkeypatch):
    def down(*a, **k):
        raise storage.StorageError("Supabase is not reachable: timeout")
    monkeypatch.setattr(storage, "_request", down)
    storage._cache.clear()
    r = tools.get_client_profile(104)
    assert "error" in r and "Supabase" in r["error"]
