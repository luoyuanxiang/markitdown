import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("MDW_URL_ALLOWLIST", "example.com")
os.environ.setdefault("MDW_MAX_FILE_BYTES", "20971520")
os.environ.setdefault("MDW_LLM_HOST_ALLOWLIST", "127.0.0.1,localhost,llm.internal")

from markitdown_web.main import app  # noqa: E402

TEST_FILES = Path(__file__).resolve().parents[2] / "markitdown" / "tests" / "test_files"


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
