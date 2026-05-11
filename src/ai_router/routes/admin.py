"""Admin & observability endpoints: /healthz, /admin/stats, /admin/provider."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..router import AIRouter
from ..storage.conversations import get_stats
from ..storage.db import get_session

router = APIRouter()


def _get_ai_router(request: Request) -> AIRouter:
    return request.app.state.ai_router  # type: ignore[no-any-return]


@router.get("/healthz")
async def healthz(request: Request) -> dict[str, object]:
    ai_router = _get_ai_router(request)
    providers_status: dict[str, object] = {}

    for name, provider in ai_router.get_all_providers().items():
        reachable, latency_ms = await provider.check_health()
        providers_status[name] = {"reachable": reachable, "latency_ms": latency_ms}

    overall = all(
        v["reachable"]  # type: ignore[index]
        for v in providers_status.values()
    ) if providers_status else False

    return {
        "status": "ok" if overall else "degraded",
        "active_provider": ai_router.active_provider_name,
        "providers": providers_status,
    }


@router.get("/admin/stats")
async def stats(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    data = await get_stats(session)
    ai_router = _get_ai_router(request)
    return {
        "active_provider": ai_router.active_provider_name,
        **data,
    }


class ProviderSwitchRequest(BaseModel):
    provider: str


@router.post("/admin/provider")
async def switch_provider(body: ProviderSwitchRequest) -> dict[str, str]:
    # Phase 2: implement provider switching
    raise HTTPException(
        status_code=501,
        detail={
            "error": {
                "message": "Provider switching is not implemented in Phase 1.",
                "type": "not_implemented",
                "code": 501,
            }
        },
    )
