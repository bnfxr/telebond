from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from .api.routes import public_router, router
from .auth import telegram_user
from .config import settings
from .db import SessionLocal, init_db
from .models import Country
from .seed import seed_demo


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.auto_seed and settings.data_source == "fixtures":
        with SessionLocal() as session:
            if session.scalar(select(Country.code).limit(1)) is None:
                seed_demo(session)
    yield


app = FastAPI(
    title="TeleBond API",
    version="0.1.0",
    description="European government bond ladder, history and comparison API.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(public_router)
app.include_router(router, dependencies=[Depends(telegram_user)])


@app.middleware("http")
async def _no_cache_index(request: Request, call_next):
    response = await call_next(request)
    if request.url.path in {"/", "/index.html"}:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


def _frontend_dist() -> Path | None:
    if settings.frontend_dist:
        candidate = Path(settings.frontend_dist)
        return candidate if candidate.exists() else None
    candidate = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    return candidate if candidate.exists() else None


dist = _frontend_dist()
if dist is not None:
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
