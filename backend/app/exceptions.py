"""Application exception hierarchy and FastAPI exception handlers.

Routers/services raise the typed ``AppException`` subclasses below; the handlers
registered via :func:`register_exception_handlers` translate them into a
consistent JSON error envelope.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("vitalens.exceptions")


class AppException(Exception):
    """Base class for all application-level errors.

    Attributes:
        message: Human-readable error description.
        code: Machine-readable error code (e.g. ``NOT_FOUND``).
        status_code: HTTP status code to return.
    """

    def __init__(
        self,
        message: str,
        code: str = "APP_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    ) -> None:
        self.message = message
        self.code = code
        self.status_code = status_code
        super().__init__(message)


class NotFoundError(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str = "Resource") -> None:
        super().__init__(f"{resource} not found", "NOT_FOUND", status.HTTP_404_NOT_FOUND)


class ConflictError(AppException):
    """Raised when an operation conflicts with existing state (e.g. duplicate)."""

    def __init__(self, message: str = "Resource conflict") -> None:
        super().__init__(message, "CONFLICT", status.HTTP_409_CONFLICT)


class UnauthorizedError(AppException):
    """Raised when authentication is missing or invalid."""

    def __init__(self, message: str = "Not authenticated") -> None:
        super().__init__(message, "UNAUTHORIZED", status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(AppException):
    """Raised when an authenticated user lacks permission for an action."""

    def __init__(self, message: str = "Forbidden") -> None:
        super().__init__(message, "FORBIDDEN", status.HTTP_403_FORBIDDEN)


class ConsentRequiredError(AppException):
    """Raised when an action needs a consent the user has not given."""

    def __init__(
        self, message: str = "Data-processing consent is required to scan meals"
    ) -> None:
        super().__init__(message, "CONSENT_REQUIRED", status.HTTP_403_FORBIDDEN)


class RateLimitError(AppException):
    """Raised when a client sends too many requests in a short time."""

    def __init__(
        self, message: str = "Too many requests. Please wait and try again."
    ) -> None:
        super().__init__(
            message, "RATE_LIMITED", status.HTTP_429_TOO_MANY_REQUESTS
        )


class ValidationError(AppException):
    """Raised when input fails domain-level validation."""

    def __init__(self, message: str = "Validation failed") -> None:
        super().__init__(
            message, "VALIDATION_ERROR", status.HTTP_422_UNPROCESSABLE_ENTITY
        )


def _error_body(code: str, message: str, details: object | None = None) -> dict:
    """Build the standard JSON error envelope."""
    body: dict = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return body


def register_exception_handlers(app: FastAPI) -> None:
    """Register exception handlers for the application's error types."""

    @app.exception_handler(AppException)
    async def _handle_app_exception(
        request: Request, exc: AppException
    ) -> JSONResponse:
        logger.warning(
            "AppException on %s %s: %s",
            request.method,
            request.url.path,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_request_validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.info(
            "Request validation failed on %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "VALIDATION_ERROR", "Request validation failed", exc.errors()
            ),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled exception on %s %s",
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body("INTERNAL_ERROR", "An unexpected error occurred"),
        )
