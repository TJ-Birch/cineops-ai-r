import os

import pytest

os.environ["DATABASE_URL"] = "sqlite://"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
