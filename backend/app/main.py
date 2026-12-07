"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.profile import router as profile_router
from app.api.test_databricks_route import router as test_databricks_router
from app.api.test_gemini_route import router as test_gemini_router
from app.api.test_postgres_route import router as test_postgres_router
from app.core.config import settings
from app.services import postgres_service

# uvicorn configures only its own loggers; use one so startup messages show in deploy logs.
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Apply pending schema migrations before serving. Without DATABASE_URL (unit tests,
    # Gemini-only local runs) the app still starts; persistence calls then fail clearly.
    if settings.database_url is not None:
        applied = postgres_service.run_migrations()
        if applied:
            logger.info("Applied migrations: %s", ", ".join(applied))
    else:
        logger.warning("DATABASE_URL is not set; persistence is unavailable.")
    yield
    postgres_service.close_pool()


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    lifespan=lifespan,
)

app.include_router(health_router)
app.include_router(test_gemini_router)
app.include_router(profile_router)
app.include_router(test_databricks_router)
app.include_router(test_postgres_router)
app.include_router(auth_router)

from app.api.agent import router as agent_router
from app.api.opportunities import router as opportunities_router
from app.api.swipes import router as swipes_router
from app.api.vocab import router as vocab_router

app.include_router(opportunities_router)
app.include_router(agent_router)
app.include_router(swipes_router)
app.include_router(vocab_router)
