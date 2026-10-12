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
