"""Unit test skeleton for provider detection."""

import pytest
from providers.openai import CodexAdapter


@pytest.mark.asyncio
async def test_codex_health_missing():
    adapter = CodexAdapter(binary="definitely-not-a-real-binary-xyz")
    result = await adapter.health()
    assert result["status"] == "missing"
