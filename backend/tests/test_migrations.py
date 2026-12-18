"""Run the full Alembic chain on temporary PostgreSQL databases.

Skipped unless TEST_POSTGRES_URL names a server where databases can be created.
"""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
SERVER_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not SERVER_URL, reason="TEST_POSTGRES_URL is not set")


@pytest.fixture
def database(monkeypatch):
    name = f"fieldnote_test_{uuid4().hex}"
    url = make_url(SERVER_URL).set(database=name)
    admin = create_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_engine(url)
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    try:
        yield config, engine
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        admin.dispose()


def test_empty_database_upgrades_to_current_models(database):
    config, engine = database
    command.upgrade(config, "head")
    command.check(config)  # raises if the schema differs from the models
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM products")).scalar_one() == 0


def test_partial_catalogue_is_still_refused(database):
    config, engine = database
    command.upgrade(config, "0005_rate_limit_events")
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO suppliers VALUES ('SUP-001', 'Supplier', 5, 0.9)"))
        connection.execute(text("INSERT INTO products VALUES ('SKU-0001', 'Old', 'Pantry', 2.05, 'SUP-001', 5, 10, 'active')"))
    with pytest.raises(RuntimeError, match="does not match approved INR map"):
        command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT unit_price FROM products")).scalar_one() == 2.05
