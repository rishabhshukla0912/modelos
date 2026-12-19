"""Multi-agent sequential handoff with a single retry per step.

Each agent sees the project instructions and the previous agent's result.
A failed step is retried once. The thread id is stable for the whole run.
"""

from __future__ import annotations

from engine.workflows import run_task


async def run_team(
    prompt: str,
    providers: list[str],
    workspace: str = ".",
    approval_policy: str = "ask",
    instructions: str = "",
    thread_id: str | None = None,
) -> dict:
    context_lines: list[str] = []
    if instructions.strip():
        context_lines.append(f"Instructions: {instructions.strip()}")
    steps: list[dict] = []
    for index, provider in enumerate(providers):
        brief = "\n".join(context_lines)
        task = prompt if not brief else f"{brief}\n\nContinue. Do not rewrite paths already handled.\n\nTask: {prompt}"
        step_thread = f"{thread_id or 'team'}-{index}"
        last: dict = {}
        for attempt in range(2):
            last = await run_task(
                task,
                preferred_provider=provider,
                workspace=workspace,
                approval_policy=approval_policy,
                thread_id=f"{step_thread}-a{attempt}",
            )
            if last.get("status") != "error" and not (last.get("state") or {}).get("error"):
                break
        result_text = ((last.get("state") or {}).get("result") or "").strip()
        context_lines.append(f"{provider}: {result_text or last.get('status')}")
        steps.append({"provider": provider, "attempts": attempt + 1, "result": last})
    return {"status": "completed", "thread_id": thread_id, "steps": steps}
