"""Ponto de entrada da aplicação Turno (reescrita completa em Python)."""

from __future__ import annotations

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from turno import __version__
from turno.config import STATIC_DIR
from turno.database import init_db
from turno.routes_api import router as api_router
from turno.routes_pages import router as pages_router

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" fill="#2563eb"/><circle cx="32" cy="32" r="22" fill="none" stroke="#fff" stroke-width="4"/><path d="M32 18v15l10 6" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(seed_demo=True)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Turno - Gestão Simples de Turnos",
        version=__version__,
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(pages_router)
    app.include_router(api_router)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return Response(content=FAVICON_SVG, media_type="image/svg+xml")

    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
