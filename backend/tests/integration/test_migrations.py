"""W1-AC8: migrations apply cleanly, match the models, and seed the AUTH-1 user."""

import asyncio
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from kadha_studio.core.domain import FIXED_USER_EMAIL, FIXED_USER_ID

BACKEND = Path(__file__).resolve().parents[2]


def alembic_config(url: str) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["database_url"] = url
    return config


@pytest.fixture(scope="module")
def migrated(postgres_url: str) -> str:
    command.upgrade(alembic_config(postgres_url), "head")
    return postgres_url


def test_no_drift_between_models_and_migrations(migrated: str) -> None:
    command.check(alembic_config(migrated))  # raises if autogenerate would emit changes


def test_fixed_user_seeded(migrated: str) -> None:
    async def fetch() -> tuple[object, ...]:
        engine = create_async_engine(migrated)
        async with engine.connect() as conn:
            row = (await conn.execute(text("SELECT id, email FROM users"))).one()
        await engine.dispose()
        return tuple(row)

    assert asyncio.run(fetch()) == (FIXED_USER_ID, FIXED_USER_EMAIL)


def test_status_check_constraint(migrated: str) -> None:
    async def insert_bad() -> None:
        engine = create_async_engine(migrated)
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    text(
                        "INSERT INTO projects"
                        " (id, user_id, title, language, target_seconds, status)"
                        " VALUES (gen_random_uuid(), :u, 't', 'en', 60, 'BOGUS')"
                    ),
                    {"u": FIXED_USER_ID},
                )
        finally:
            await engine.dispose()

    with pytest.raises(IntegrityError):
        asyncio.run(insert_bad())


def test_downgrade_and_upgrade_again(migrated: str) -> None:
    config = alembic_config(migrated)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
