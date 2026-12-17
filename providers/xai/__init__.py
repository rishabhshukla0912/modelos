"""Improved Grok Build adapter with real version probing."""

import asyncio
from typing import AsyncIterator

from providers.base import AgentEvent, AgentRequest, ProviderAdapter
from runtime.process import run_command, which


class GrokAdapter(ProviderAdapter):
    name = "xai"
    capabilities = {
        "interactive": True,
        "streaming": True,
        "file_editing": True,
        "terminal": True,
        "approval_events": False,
        "native_usage": False,
        "session_resume": False,
    }

    def __init__(self, binary: str = "grok"):
        self.binary = binary
        self._sessions: dict[str, asyncio.Task] = {}

    async def health(self) -> dict:
        path = await which(self.binary)
        if not path:
            return {"status": "missing", "binary": self.binary}
        result = await run_command([path, "--version"])
        version = result.stdout.strip() or result.stderr.strip() or "unknown"
        return {
            "status": "ok" if result.returncode == 0 else "error",
            "binary": path,
            "version": version.split("\n")[0],
            "acp": "unverified",
        }

    async def authenticate(self) -> dict:
        path = await which(self.binary)
        if not path:
            return {"authenticated": False, "method": "native", "detail": "binary missing"}
        return {
            "authenticated": None,
            "method": "native",
            "detail": "auth probe not yet implemented; validate Grok CLI login and ACP support",
        }

    async def start(self, request: AgentRequest) -> str:
        return f"grok-{request.task_id[:8]}"

    async def stream(self, session_id: str) -> AsyncIterator[AgentEvent]:
        yield AgentEvent("session.started", {"session_id": session_id, "provider": self.name})
        await asyncio.sleep(0.1)
        yield AgentEvent("message.delta", {"text": "[Grok adapter ready — replace with real ACP stream]"})
        yield AgentEvent("session.completed", {"session_id": session_id})

    async def interrupt(self, session_id: str) -> None:
        task = self._sessions.pop(session_id, None)
        if task:
            task.cancel()

    async def get_usage(self) -> dict:
        return {
            "provider": self.name,
            "usage_source": "unavailable",
            "input_tokens": None,
            "output_tokens": None,
            "remaining": None,
        }
