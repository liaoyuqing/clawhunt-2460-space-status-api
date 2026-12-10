"""FastAPI application factory."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import leases, space_status
from .services.errors import DomainError


def create_app() -> FastAPI:
    app = FastAPI(
        title="Member Space Sales Workbench - Space Status & Expiring Leases",
        version="1.0.0",
        description=(
            "Space-status queries, occupancy/contracted rate summary, expiring-lease "
            "listing and member-manager renewal reminders."
        ),
    )

    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "code": exc.code})

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(space_status.router)
    app.include_router(leases.router)
    return app


app = create_app()
