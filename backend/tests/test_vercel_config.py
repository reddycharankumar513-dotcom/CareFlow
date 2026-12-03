import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def hosted(**changes):
    values = {
        "VERCEL": True,
        "VERCEL_ENV": "preview",
        "APP_ENV": "production",
        "DATABASE_URL": "postgresql+psycopg://synthetic:synthetic@db.invalid/careflow",
        "SECRET_KEY": "synthetic-only-test-secret-" * 3,
        "ASSISTANT_TRANSCRIPT_KEY": "synthetic-config-test-value",
    }
    return Settings(_env_file=None, **{**values, **changes})


def test_hosted_postgres_config_and_development_isolation():
    assert hosted().hosted_vercel
    assert not Settings(_env_file=None, VERCEL=True, VERCEL_ENV="development").hosted_vercel


@pytest.mark.parametrize(
    "changes",
    [
        {"DATABASE_URL": "sqlite:///./careflow_dev.db"},
        {"APP_ENV": "development"},
        {"SECRET_KEY": "careflow-dev-secret"},
        {"ASSISTANT_TRANSCRIPT_KEY": ""},
    ],
)
def test_cloud_configuration_fails_closed(changes):
    with pytest.raises(ValidationError):
        hosted(**changes)


def test_services_route_only_to_frontend_and_binding_is_declared_on_caller():
    root = Path(__file__).resolve().parents[2]
    config = json.loads((root / "vercel.json").read_text())
    assert config["services"]["backend"]["root"] == "."
    assert config["services"]["backend"]["entrypoint"] == "backend.vercel_entry:app"
    assert config["services"]["frontend"]["bindings"] == [
        {"type": "service", "service": "backend", "format": "url", "env": "BACKEND_INTERNAL_URL"}
    ]
    assert all(route["destination"]["service"] == "frontend" for route in config["rewrites"])
    assert config["rewrites"][-1]["source"] == "/(.*)"
    assert not (root / "frontend/vercel.json").exists()


def test_hosted_lifespan_performs_no_schema_creation_or_demo_seeding(monkeypatch):
    import asyncio

    from app import main

    monkeypatch.setattr(main.settings, "VERCEL", True)
    monkeypatch.setattr(main.settings, "VERCEL_ENV", "preview")

    def forbidden(*args, **kwargs):
        raise AssertionError("Cloud startup must not mutate schema or seed demonstration accounts")

    monkeypatch.setattr(main.Base.metadata, "create_all", forbidden)
    monkeypatch.setattr(main, "ensure_seed_data", forbidden)

    async def start():
        async with main.lifespan(main.app):
            pass

    asyncio.run(start())


def test_vercel_selected_pyproject_declares_all_runtime_dependencies():
    import tomllib

    root = Path(__file__).resolve().parents[2]
    metadata = tomllib.loads((root / "backend/pyproject.toml").read_text())
    requirements = {
        line.strip()
        for line in (root / "requirements.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert set(metadata["project"]["dependencies"]) == requirements
    assert metadata["project"]["requires-python"] == ">=3.12,<3.13"
    assert (root / "backend/.python-version").read_text().strip() == "3.12"
