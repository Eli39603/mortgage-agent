"""Shared test setup: tests always use the local CSV files, never Supabase."""

import pytest


@pytest.fixture(autouse=True)
def local_storage_only(monkeypatch):
    monkeypatch.delenv("STORAGE", raising=False)
