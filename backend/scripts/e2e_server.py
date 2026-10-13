"""Backend for the end-to-end tests (frontend/e2e): a fresh data folder, migrations, a
few mannequin photos as fixtures, then the API on 127.0.0.1:8000.

    python scripts/e2e_server.py

E2E_DATA (default: a new temporary folder) is the data folder; the fixtures are written to
frontend/e2e/.fixtures. No pose model: photos stay unaligned, which the tests expect.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
FIXTURES = ROOT / "frontend" / "e2e" / ".fixtures"


def main() -> None:
    data = Path(os.environ.get("E2E_DATA") or tempfile.mkdtemp(prefix="flex-e2e-"))
    env = {
        **os.environ,
        "DATA_DIR": str(data),
        "MODELS_DIR": str(data / "no-models"),
        "SECRET_KEY": "e2e-only-not-a-secret-but-long-enough-for-hs256",
        "SHARE_LINKS_ENABLED": "true",
    }
    if not (FIXTURES / "metrics.csv").exists():
        mannequin = ROOT / "scripts" / "demo" / "mannequin.py"
        subprocess.run(  # noqa: S603 (our own script)
            [sys.executable, str(mannequin), str(FIXTURES), "--sessions", "3"], check=True
        )
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True
    )
    os.chdir(BACKEND)
    sys.path.insert(0, str(BACKEND))
    os.environ.update(env)
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
