"""Human verification records for completed analysis runs."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.applications import JobStatus, _load_job
from app.api.reviewer_auth import current_reviewer
from app.core.config import settings

router = APIRouter()


class ReviewSummaryRequest(BaseModel):
    run_ids: list[UUID] = Field(max_length=100)


class ReviewUpdate(BaseModel):
    action_id: str = Field(pattern=r"^[a-z0-9-]{1,80}$")
    status: Literal["pending", "confirmed", "incorrect", "needs_documents"]
    note: str = Field(default="", max_length=4000)


def _dsn() -> str:
    return settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def _history_id(run_id: UUID) -> str:
    job = _load_job(str(run_id))
    if job is None or job.status != JobStatus.COMPLETED or job.result is None:
        raise HTTPException(404, "Completed analysis not found")
    return str(run_id)


def _ensure_table(connection: psycopg.Connection) -> None:
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reviewer_verifications (
            run_id UUID NOT NULL,
            action_id TEXT NOT NULL,
            status TEXT NOT NULL,
            note TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (run_id, action_id)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reviewer_verification_events (
            id BIGSERIAL PRIMARY KEY,
            run_id UUID NOT NULL,
            action_id TEXT NOT NULL,
            previous_status TEXT,
            status TEXT NOT NULL,
            note TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        )
    """)


@router.post("/summaries")
def review_summaries(payload: ReviewSummaryRequest, reviewer: Annotated[str, Depends(current_reviewer)]) -> dict:
    run_ids = list(dict.fromkeys(payload.run_ids))
    if not run_ids:
        return {"items": {}}
    try:
        with psycopg.connect(_dsn()) as connection:
            _ensure_table(connection)
            rows = connection.execute("""
                SELECT run_id, action_id, status, reviewer, updated_at
                FROM reviewer_verifications WHERE run_id = ANY(%s)
            """, (run_ids,)).fetchall()
            event_rows = connection.execute("""
                SELECT run_id, reviewer, created_at FROM reviewer_verification_events
                WHERE run_id = ANY(%s) ORDER BY created_at DESC, id DESC
            """, (run_ids,)).fetchall()
    except psycopg.Error as error:
        raise HTTPException(503, "Review summaries unavailable") from error
    summaries = {str(run_id): {"reviewers": [], "latest_reviewer": None, "last_reviewed": None,
                               "total": 0, "confirmed": 0, "needs_attention": 0} for run_id in run_ids}
    for run_id, _, status, _, _ in rows:
        summary = summaries[str(run_id)]
        summary["total"] += 1
        if status == "confirmed":
            summary["confirmed"] += 1
        elif status in {"incorrect", "needs_documents"}:
            summary["needs_attention"] += 1
    for run_id, reviewer, created_at in event_rows:
        summary = summaries[str(run_id)]
        if summary["last_reviewed"] is None:
            summary["latest_reviewer"] = reviewer
            summary["last_reviewed"] = created_at
        if reviewer not in summary["reviewers"]:
            summary["reviewers"].append(reviewer)
    return {"items": summaries}
@router.get("/{run_id}")
def get_reviews(run_id: UUID, reviewer: Annotated[str, Depends(current_reviewer)]) -> dict:
    _history_id(run_id)
    try:
        with psycopg.connect(_dsn()) as connection:
            _ensure_table(connection)
            items = connection.execute("SELECT action_id, status, note, reviewer, updated_at FROM reviewer_verifications WHERE run_id = %s ORDER BY action_id", (run_id,)).fetchall()
            events = connection.execute("SELECT action_id, previous_status, status, note, reviewer, created_at FROM reviewer_verification_events WHERE run_id = %s ORDER BY id", (run_id,)).fetchall()
    except psycopg.Error as error:
        raise HTTPException(503, "Review storage unavailable") from error
    return {"items": [dict(zip(("action_id", "status", "note", "reviewer", "updated_at"), row)) for row in items],
            "events": [dict(zip(("action_id", "previous_status", "status", "note", "reviewer", "created_at"), row)) for row in events]}


@router.put("/{run_id}")
def update_review(run_id: UUID, payload: ReviewUpdate, reviewer: Annotated[str, Depends(current_reviewer)]) -> dict:
    _history_id(run_id)
    now = datetime.now(UTC)
    try:
        with psycopg.connect(_dsn()) as connection:
            _ensure_table(connection)
            previous = connection.execute("SELECT status FROM reviewer_verifications WHERE run_id = %s AND action_id = %s FOR UPDATE", (run_id, payload.action_id)).fetchone()
            connection.execute("""INSERT INTO reviewer_verifications (run_id, action_id, status, note, reviewer, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (run_id, action_id) DO UPDATE
                SET status = EXCLUDED.status, note = EXCLUDED.note, reviewer = EXCLUDED.reviewer, updated_at = EXCLUDED.updated_at""",
                (run_id, payload.action_id, payload.status, payload.note.strip(), reviewer, now))
            connection.execute("""INSERT INTO reviewer_verification_events
                (run_id, action_id, previous_status, status, note, reviewer, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (run_id, payload.action_id, previous[0] if previous else None, payload.status, payload.note.strip(), reviewer, now))
    except psycopg.Error as error:
        raise HTTPException(503, "Review was not saved") from error
    return get_reviews(run_id, reviewer)
