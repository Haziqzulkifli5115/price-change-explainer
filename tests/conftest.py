import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="session")
def ds():
    from pcx import dataset
    return dataset.load(ROOT / "sample_data" / "sap_exports", ROOT / "sample_data" / "company_excel")
