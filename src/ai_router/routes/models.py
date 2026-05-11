"""GET /v1/models — list available models."""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..router import AIRouter
from ..schemas.openai import ModelList, ModelObject

router = APIRouter()


def _get_ai_router(request: Request) -> AIRouter:
    return request.app.state.ai_router  # type: ignore[no-any-return]


@router.get("/v1/models")
async def list_models(request: Request) -> ModelList:
    ai_router = _get_ai_router(request)
    provider = ai_router.get_active_provider()

    models: list[ModelObject] = []

    if provider.name == "ollama":
        from ..providers.ollama import OllamaProvider
        import httpx

        assert isinstance(provider, OllamaProvider)
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{provider._base_url}/api/tags", timeout=5.0
                )
                if resp.status_code == 200:
                    data = resp.json()
                    for m in data.get("models", []):
                        models.append(ModelObject(id=m["name"], owned_by="ollama"))
        except Exception:
            pass

    if not models:
        models.append(ModelObject(id="local", owned_by="local"))

    return ModelList(data=models)
