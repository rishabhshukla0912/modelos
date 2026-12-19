"""Provider adapter contract.

Matches the interface defined in the ModelOS architecture blueprint.
Adapters wrap native tools; they never reimplement agent loops.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import AsyncIterator, Literal


@dataclass
class AgentRequest:
    task_id: str
    prompt: str
    workspace: str
    session_id: str | None = None
    mode: Literal["chat", "plan", "execute", "review"] = "execute"
    approval_policy: str = "ask"


@dataclass
class AgentEvent:
    event_type: str
    content: dict


class ProviderAdapter(ABC):
    """Common contract for all provider integrations."""

    name: str
    capabilities: dict

    @abstractmethod
    async def health(self) -> dict:
        """Return version, binary path, and basic readiness."""
        ...

    @abstractmethod
    async def authenticate(self) -> dict:
        """Check native auth status without exposing credentials."""
        ...

    @abstractmethod
    async def start(self, request: AgentRequest) -> str:
        """Start a session and return the provider session id."""
        ...

    @abstractmethod
    async def stream(self, session_id: str) -> AsyncIterator[AgentEvent]:
        """Yield normalized events for an active session."""
        ...

    @abstractmethod
    async def interrupt(self, session_id: str) -> None:
        """Cleanly interrupt a running session."""
        ...

    @abstractmethod
    async def get_usage(self) -> dict:
        """Return usage info with explicit provenance. Never invent numbers."""
        ...


LOGIN_HINTS = ("logged in", "authenticated", "signed in", "login successful")
LOGOUT_HINTS = ("not logged", "not authenticated", "please login", "please log in", "sign in", "run `login`")


async def probe_auth(binary_path: str, args: list[str]) -> dict:
    """Run a native status command. Returns a boolean, never credentials or raw output."""
    from runtime.process import run_command

    result = await run_command([binary_path, *args])
    blob = f"{result.stdout} {result.stderr}".lower()
    if any(hint in blob for hint in LOGOUT_HINTS):
        return {"authenticated": False, "method": "native", "detail": "native login required"}
    if any(hint in blob for hint in LOGIN_HINTS):
        return {"authenticated": True, "method": "native", "detail": "native session present"}
    return {"authenticated": None, "method": "native", "detail": "probe inconclusive; use the CLI login"}
