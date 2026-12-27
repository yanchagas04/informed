import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from src import cli
from src.config import get_settings

ROOT = Path(__file__).parent.parent


@pytest.fixture(autouse=True)
def fresh_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_command_without_database_url_explains_what_to_do(tmp_path: Path) -> None:
    # Processo separado e pasta sem .env, como em um clone recém-feito.
    env = {key: value for key, value in os.environ.items() if key != "DATABASE_URL"}
    command = Path(sys.executable).parent / "informed"

    result = subprocess.run(
        [command],
        cwd=tmp_path,
        env=env | {"PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 1
    assert "DATABASE_URL" in result.stderr and ".env.example" in result.stderr
    assert "Traceback" not in result.stderr


def test_command_starts_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[str] = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: started.append(app))

    cli.run()

    assert started == ["src.main:app"]
