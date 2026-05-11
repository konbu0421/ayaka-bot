"""Observer service — daily conversation summarizer for Yoi companion."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator

import structlog
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .summarize import DailySummarizer

logger = structlog.get_logger(__name__)

SUMMARIES_DIR = Path(os.getenv("SUMMARIES_PATH", "./summaries"))
AI_ROUTER_URL = os.getenv("AI_ROUTER_URL", "http://localhost:8000")
SQLITE_PATH = os.getenv("SQLITE_PATH", "./data/router.db")
JST = timezone(timedelta(hours=9))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    SUMMARIES_DIR.mkdir(parents=True, exist_ok=True)
    app.state.summarizer = DailySummarizer(
        sqlite_path=SQLITE_PATH,
        ai_router_url=AI_ROUTER_URL,
        summaries_dir=SUMMARIES_DIR,
    )
    logger.info("observer_ready", summaries_dir=str(SUMMARIES_DIR))
    yield
    logger.info("observer_shutdown")


app = FastAPI(
    title="Yoi Observer",
    description="Daily conversation summarizer for Yoi AI companion",
    version="0.1.0",
    lifespan=lifespan,
)


class SummarizeRequest(BaseModel):
    target_date: date | None = None  # defaults to yesterday JST


class SummarizeResponse(BaseModel):
    target_date: str
    summary: str
    message_count: int
    saved_path: str


class SummaryListItem(BaseModel):
    date: str
    path: str
    size_bytes: int


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "yoi-observer"}


@app.post("/summarize", response_model=SummarizeResponse)
async def summarize(req: SummarizeRequest) -> SummarizeResponse:
    target = req.target_date or (datetime.now(JST).date() - timedelta(days=1))

    logger.info("summarize_requested", target_date=str(target))

    try:
        result = await app.state.summarizer.run(target)
    except Exception as exc:
        logger.error("summarize_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return SummarizeResponse(
        target_date=str(target),
        summary=result["summary"],
        message_count=result["message_count"],
        saved_path=result["saved_path"],
    )


@app.get("/summaries", response_model=list[SummaryListItem])
async def list_summaries() -> list[SummaryListItem]:
    items: list[SummaryListItem] = []
    for path in sorted(SUMMARIES_DIR.glob("*.md"), reverse=True):
        items.append(SummaryListItem(
            date=path.stem,
            path=str(path),
            size_bytes=path.stat().st_size,
        ))
    return items


@app.get("/summaries/{summary_date}")
async def get_summary(summary_date: str) -> dict[str, str]:
    try:
        date.fromisoformat(summary_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.") from exc

    path = SUMMARIES_DIR / f"{summary_date}.md"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"No summary found for {summary_date}")

    return {"date": summary_date, "content": path.read_text(encoding="utf-8")}
