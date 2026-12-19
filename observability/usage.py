"""Usage ledger summaries. Never invents token counts."""

from __future__ import annotations

from sqlalchemy import func, select

from storage.db import session
from storage.models import UsageLedger, WorkflowRun


def record_usage(
    task_id: str,
    provider: str,
    session_id: str | None,
    usage: dict | None,
) -> None:
    usage = usage or {}
    with session() as db:
        db.add(
            UsageLedger(
                task_id=task_id,
                provider=provider,
                session_id=session_id,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
                source=usage.get("source") or "unavailable",
            )
        )
        db.commit()


def usage_summary() -> dict:
    with session() as db:
        rows = db.scalars(select(UsageLedger).order_by(UsageLedger.id.desc()).limit(50)).all()
        totals = db.execute(
            select(
                UsageLedger.provider,
                func.sum(UsageLedger.total_tokens),
                func.count(UsageLedger.id),
            ).group_by(UsageLedger.provider)
        ).all()
        runs = db.scalars(select(WorkflowRun).order_by(WorkflowRun.updated_at.desc()).limit(20)).all()
    return {
        "rows": [
            {
                "task_id": row.task_id,
                "provider": row.provider,
                "session_id": row.session_id,
                "prompt_tokens": row.prompt_tokens,
                "completion_tokens": row.completion_tokens,
                "total_tokens": row.total_tokens,
                "source": row.source,
            }
            for row in rows
        ],
        "by_provider": [
            {"provider": provider, "total_tokens": total, "rows": count}
            for provider, total, count in totals
        ],
        "limits": {
            "remaining": None,
            "source": "unavailable",
            "detail": "Native CLIs do not expose a subscription remaining count to ModelOS.",
        },
        "activity": [
            {
                "thread_id": run.thread_id,
                "provider": run.provider,
                "status": run.status,
                "prompt": run.prompt[:120],
            }
            for run in runs
        ],
    }
