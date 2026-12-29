from pathlib import Path

import pytest

SAMPLES = Path(__file__).resolve().parents[2] / "web/public/samples"


@pytest.fixture
def samples() -> Path:
    return SAMPLES
