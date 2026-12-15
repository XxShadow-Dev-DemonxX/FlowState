from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = sorted((ROOT / "samples").glob("asb_*.csv"))
GOLDEN = Path(__file__).resolve().parent / "golden"


@pytest.fixture
def sample_paths():
    assert SAMPLES, "sample statements missing"
    return SAMPLES
