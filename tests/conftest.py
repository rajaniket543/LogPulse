from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from logpulse.synthetic import write_fixtures  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def fixtures() -> Path:
    if not list(FIXTURES.glob("synthetic_*.log")):
        write_fixtures(FIXTURES)
    return FIXTURES
