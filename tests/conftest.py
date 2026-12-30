import pytest

from engine.workflows import close_checkpointer


@pytest.fixture(scope="session", autouse=True)
async def close_db_after_tests():
    yield
    await close_checkpointer()