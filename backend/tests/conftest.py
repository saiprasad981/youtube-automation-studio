from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import SecretStore
from app.database.session import Base


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    """Provide an isolated SQLite DB, SecretStore, and storage dirs per test."""
    db_path = tmp_path / "test_studio.db"
    vault_path = tmp_path / ".vault.bin"
    master_key_path = tmp_path / ".master.key"

    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    store = SecretStore(vault_path=vault_path, master_key_path=master_key_path)
    monkeypatch.setattr("app.core.security._secret_store", store)
    monkeypatch.setattr("app.services.oauth.google_oauth.get_secret_store", lambda: store)
    monkeypatch.setattr("app.services.ai.router.get_secret_store", lambda: store)
    monkeypatch.setattr("app.services.whop.client.get_secret_store", lambda: store)

    yield {"db_factory": TestingSession, "engine": engine, "tmp_path": tmp_path, "store": store}
    engine.dispose()
