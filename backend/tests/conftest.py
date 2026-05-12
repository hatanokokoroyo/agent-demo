from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.settings import Settings
from app.main import create_app


@pytest.fixture
def app_settings(tmp_path: Path) -> Settings:
    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir(parents=True, exist_ok=True)

    return Settings(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        workspace_root=workspace_root,
        cors_origins=[],
    )


@pytest.fixture
def client(app_settings: Settings) -> TestClient:
    with TestClient(create_app(app_settings)) as test_client:
        yield test_client


@pytest.fixture
def session_maker(client: TestClient) -> async_sessionmaker:
    return client.app.state.session_maker
