"""Every test gets its own SQLite file, away from data/pet.sqlite3."""

import pytest

from backend import state


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setenv("PET_AI_DB", str(tmp_path / "pet.sqlite3"))
    state.reset_for_tests()
    yield
