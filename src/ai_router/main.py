"""FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from .characters import CharacterLoader
from .config import get_router_config
from .observability.logging import get_logger, setup_logging
from .router import AIRouter
from .routes import admin, chat, models
from .storage.db import init_db

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    config = get_router_config()
    setup_logging(config.logging.level)

    logger.info("startup", active_provider=config.active_provider)

    await init_db(config.storage.sqlite_path)

    app.state.ai_router = AIRouter(config)
    app.state.char_loader = CharacterLoader(config)

    logger.info("ready", port=config.server.port)
    yield
    logger.info("shutdown")


app = FastAPI(
    title="AI Router",
    description="OpenAI-compatible hybrid AI router for local and cloud LLMs",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(chat.router)
app.include_router(models.router)
app.include_router(admin.router)
