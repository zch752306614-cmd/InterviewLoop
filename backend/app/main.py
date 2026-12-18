"""Application entrypoint, analogous to SpringApplication auto-configuration.

uvicorn app.main:app 中的 app 即下方实例；测试可直接导入 create_app() 构造独立实例。
"""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import AppError
from app.core.logging import setup_logging


def create_app() -> FastAPI:
    """Create and wire the FastAPI application."""
    setup_logging()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        docs_url=f"{settings.api_v1_prefix}/docs",
        redoc_url=None,
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        """Map business exceptions to a stable JSON error contract."""
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    return app


app = create_app()
