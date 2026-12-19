"""Capability-aware provider routing.

Prefers a provider that is installed and whose capabilities match the task.
Keyword hints still win when the operator names a tool.
"""

from __future__ import annotations


def score_provider(name: str, prompt: str, health: dict, capabilities: dict) -> int:
    text = prompt.lower()
    score = 0
    if health.get("status") == "ok":
        score += 10
    elif health.get("status") == "missing":
        score -= 20

    if name == "openai" and any(word in text for word in ("codex", "openai", "refactor")):
        score += 6
    if name == "anthropic" and any(word in text for word in ("claude", "anthropic", "review")):
        score += 6
    if name == "xai" and any(word in text for word in ("grok", "xai")):
        score += 6

    if capabilities.get("file_editing") and any(word in text for word in ("file", "edit", "write", "readme", "md")):
        score += 2
    if capabilities.get("terminal") and any(word in text for word in ("test", "script", "command", "run")):
        score += 2
    if capabilities.get("streaming"):
        score += 1
    return score


def pick_provider(
    prompt: str,
    preferred: str | None,
    catalog: dict[str, dict],
) -> str:
    if preferred and preferred in catalog:
        return preferred
    if not catalog:
        return "openai"
    ranked = sorted(
        catalog.items(),
        key=lambda item: score_provider(item[0], prompt, item[1].get("health", {}), item[1].get("capabilities", {})),
        reverse=True,
    )
    return ranked[0][0]
