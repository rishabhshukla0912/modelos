"""Codex adapter using non-interactive `codex exec`."""

import asyncio
import json
from typing import AsyncIterator

from providers.base import AgentEvent, AgentRequest, ProviderAdapter
from runtime.process import run_command, which


class CodexAdapter(ProviderAdapter):
    name = "openai"
    capabilities = {
        "interactive": True,
        "streaming": True,
        "file_editing": True,
        "terminal": True,
        "approval_events": True,
        "native_usage": False,
        "session_resume": True,
    }

    def __init__(self, binary: str = "codex"):
        self.binary = binary
        self._processes: dict[str, asyncio.subprocess.Process] = {}

    async def health(self) -> dict:
        path = await which(self.binary)
        if not path:
            return {"status": "missing", "binary": self.binary}
        result = await run_command([path, "--version"])
        version = (result.stdout or result.stderr or "").strip().split("\n")[0] or "unknown"
        return {
            "status": "ok" if result.returncode == 0 else "error",
            "binary": path,
            "version": version,
        }

    async def authenticate(self) -> dict:
        path = await which(self.binary)
        if not path:
            return {"authenticated": False, "method": "native", "detail": "binary missing"}
        return {
            "authenticated": None,
            "method": "native",
            "detail": "run `codex login` or check status manually; adapter does not extract credentials",
        }

    async def start(self, request: AgentRequest) -> str:
        session_id = f"codex-{request.task_id[:8]}"
        path = await which(self.binary)
        if not path:
            raise RuntimeError("codex binary not found")

        # Conservative default: read-only unless approval_policy allows writes.
        sandbox_flag = []
        if getattr(request, "approval_policy", "ask") in ("auto", "full"):
            sandbox_flag = ["--full-auto"]
        cmd = [path, "exec", "--json", *sandbox_flag, request.prompt]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=request.workspace or None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        self._processes[session_id] = proc
        return session_id

    async def stream(self, session_id: str) -> AsyncIterator[AgentEvent]:
        proc = self._processes.get(session_id)
        if not proc or not proc.stdout:
            yield AgentEvent("session.failed", {"error": "no active process"})
            return

        yield AgentEvent("session.started", {"session_id": session_id, "provider": self.name})

        try:
            while True:
                line = await proc.stdout.readline()
                if not line:
                    break
                text = line.decode(errors="replace").rstrip()
                if not text:
                    continue
                try:
                    data = json.loads(text)
                    event_type = data.get("type") or data.get("event") or "message.delta"
                    yield AgentEvent(event_type, data)
                except json.JSONDecodeError:
                    yield AgentEvent("message.delta", {"text": text})
        except Exception as e:
            yield AgentEvent("session.failed", {"error": str(e)})
        finally:
            if proc.returncode is None:
                proc.terminate()
            self._processes.pop(session_id, None)
            yield AgentEvent("session.completed", {"session_id": session_id})

    async def interrupt(self, session_id: str) -> None:
        proc = self._processes.pop(session_id, None)
        if proc and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=5)
            except asyncio.TimeoutError:
                proc.kill()

    async def get_usage(self) -> dict:
        return {
            "provider": self.name,
            "usage_source": "unavailable",
            "input_tokens": None,
            "output_tokens": None,
            "remaining": None,
        }
