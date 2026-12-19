"""FastAPI application factory, CORS configuration, and unified error handlers."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.decks import router as decks_router
from app.api.formats import router as formats_router
from app.api.health import router as health_router
from app.config import get_settings
from app.schemas.deck import ErrorEnvelope
from app.services.deck_service import AppError


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(title="optcg-home API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        envelope = ErrorEnvelope(
            error_code=exc.error_code,
            message=exc.message,
            parse_errors=exc.parse_errors,
            details=exc.details,
        )
        return JSONResponse(status_code=exc.status_code, content=envelope.model_dump(mode="json"))

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        envelope = ErrorEnvelope(
            error_code="REQUEST_VALIDATION_ERROR",
            message="Request payload or query parameters failed validation.",
            parse_errors=[],
            details={"errors": exc.errors()},
        )
        return JSONResponse(status_code=422, content=envelope.model_dump(mode="json"))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code_map = {404: "NOT_FOUND", 409: "VERSION_CONFLICT"}
        envelope = ErrorEnvelope(
            error_code=code_map.get(exc.status_code, "HTTP_ERROR"),
            message=str(exc.detail),
            parse_errors=[],
            details={},
        )
        return JSONResponse(status_code=exc.status_code, content=envelope.model_dump(mode="json"))

    app.include_router(health_router)
    app.include_router(formats_router)
    app.include_router(decks_router)
    return app


app = create_app()
