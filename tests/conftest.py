from pathlib import Path

import pytest

from trampoline_scheduler import pipeline

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
COMMITTED_OUTPUTS = DATA_DIR / "created_files"


@pytest.fixture(scope="session")
def pipeline_result(tmp_path_factory):
    """Run the whole pipeline on the sample data once, into a temporary folder."""
    return pipeline.run(DATA_DIR, tmp_path_factory.mktemp("created_files"))
