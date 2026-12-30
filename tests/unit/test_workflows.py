"""Basic workflow smoke tests (no real CLIs)."""

import pytest
from engine.workflows import _extract_text, get_app


def test_extract_text_codex_item():
    content = {"item": {"text": "hello from codex"}}
    assert _extract_text(content) == "hello from codex"


def test_extract_text_grok_data():
    content = {"type": "text", "data": "hello from grok"}
    assert _extract_text(content) == "hello from grok"


def test_extract_text_direct():
    assert _extract_text({"text": "plain"}) == "plain"
    assert _extract_text({"result": "res"}) == "res"


@pytest.mark.asyncio
async def test_get_app_initializes():
    app = await get_app()
    # May be None if langgraph missing in this env, but should not raise
    assert app is None or hasattr(app, "astream")
