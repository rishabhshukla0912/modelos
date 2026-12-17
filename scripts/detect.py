#!/usr/bin/env python3
"""Quick provider detection script for the integration-layer PoC."""

import asyncio
import os
import sys

# Allow running from repo root without install
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from providers.openai import CodexAdapter
from providers.anthropic import ClaudeAdapter
from providers.xai import GrokAdapter


async def main():
    adapters = [
        CodexAdapter(binary=os.getenv("CODEX_BIN", "codex")),
        ClaudeAdapter(binary=os.getenv("CLAUDE_BIN", "claude")),
        GrokAdapter(binary=os.getenv("GROK_BIN", "grok")),
    ]
    for adapter in adapters:
        health = await adapter.health()
        auth = await adapter.authenticate()
        print(f"\n=== {adapter.name} ===")
        print(f"  health: {health}")
        print(f"  auth:   {auth}")
        print(f"  caps:   {adapter.capabilities}")


if __name__ == "__main__":
    asyncio.run(main())
