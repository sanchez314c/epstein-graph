"""FastAPI application entrypoint for the Epstein Archive backend."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.config import settings
from backend.db import close_pool, init_pool
from backend.routers import (
    admin,
    ask,
    communities,
    docs,
    entities,
    events,
    graph,
    health,
    insights,
    hypothesize,
    map,
    search,
    stats,
    timeline,
)

limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage asyncpg pool lifecycle."""
    await init_pool(settings.database_url)
    yield
    await close_pool()


app = FastAPI(
    title="Epstein Archive API",
    description="Public-interest knowledge graph over publicly-released Epstein documents.",
    version="0.1.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        f"http://localhost:{settings.frontend_port}",
        f"http://127.0.0.1:{settings.frontend_port}",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://archive.jasonpaulmichaels.co",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(stats.router)
app.include_router(entities.router)
app.include_router(graph.router)
app.include_router(timeline.router)
app.include_router(map.router)
app.include_router(events.router)
app.include_router(communities.router)
app.include_router(insights.router)
app.include_router(docs.router)
app.include_router(search.router)
app.include_router(ask.router)
app.include_router(hypothesize.router)
app.include_router(admin.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=settings.backend_port,
        reload=True,
    )
