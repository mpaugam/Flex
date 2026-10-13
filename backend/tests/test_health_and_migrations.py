from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext

from app import db
from app.models import Base
from tests.conftest import BACKEND_DIR, run_migrations


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    from app import __version__

    assert response.json() == {"status": "ok", "version": __version__}


def test_migrations_match_models(data_dir):
    """Models and migrations must not drift: autogenerate against head must find nothing."""
    run_migrations()
    with db.get_engine().connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


def test_migrations_downgrade_to_base(data_dir):
    run_migrations()
    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "base")
    run_migrations()


def test_secret_key_is_generated_once(data_dir):
    from app.security import get_secret_key

    first = get_secret_key()
    get_secret_key.cache_clear()
    assert get_secret_key() == first
    assert (data_dir / "secret_key").read_text().strip() == first


def test_migrations_keep_the_data(data_dir):
    """A migration that rebuilds a parent table (SQLite batch mode) must not cascade-delete
    its children: every migration runs with foreign keys off. Up to head and back down."""
    from sqlalchemy import text

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    run_migrations("7c3d9e2f1b55")
    with db.get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, username, weight_unit, is_admin, reminder_interval,"
                " show_bonus, token_version, created_at)"
                " VALUES (1, 'alice', 'kg', 1, 'monthly', 1, 0, '2026-01-01')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO entries (id, user_id, taken_on, created_at)"
                " VALUES (1, 1, '2026-01-02', '2026-01-02')"
            )
        )

    def count() -> int:
        with db.get_engine().connect() as connection:
            return connection.execute(text("SELECT count(*) FROM entries")).scalar_one()

    run_migrations()
    assert count() == 1
    command.downgrade(cfg, "7c3d9e2f1b55")
    assert count() == 1
    run_migrations()
    assert count() == 1
