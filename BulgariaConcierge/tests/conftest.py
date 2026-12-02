"""Test setup: isolated DB copy + trace dir, scripted LLM unless RUN_LIVE_LLM=1."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
_tmp = Path(tempfile.mkdtemp(prefix="concierge_test_"))
os.environ["HOTELS_DB_PATH"] = str(_tmp / "hotels.db")
os.environ["TRACE_DIR"] = str(_tmp / "traces")
os.environ.setdefault("CONCIERGE_TODAY", "2026-12-02")

import pytest  # noqa: E402

from concierge import hotels_db  # noqa: E402
from concierge.config import HOTELS_DB_PATH  # noqa: E402

hotels_db.build_db(HOTELS_DB_PATH, force=True)


@pytest.fixture(scope="session")
def concierge():
    from concierge.llm import llm_configured, set_llm_override
    if os.getenv("RUN_LIVE_LLM") != "1" or not llm_configured():
        from tests.scripted_llm import ScriptedChatModel
        set_llm_override(ScriptedChatModel())
    from concierge.graph import Concierge
    return Concierge().setup()


@pytest.fixture(autouse=True, scope="session")
def _cleanup():
    yield
    shutil.rmtree(_tmp, ignore_errors=True)
