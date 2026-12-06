"""Глобальные обработчики исключений REST API."""

import logging
from traceback import format_tb

from fastapi import FastAPI
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from marusya.dtos.errors import ErrorResponse
from marusya.errors import AppError
from marusya.errors import BookingNotFoundError
from marusya.errors import CancellationError
from marusya.errors import TableUnavailableError

logger = logging.getLogger(__name__)


def make_error_response(
    status_code: int,
    detail: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Создаёт HTTP-ответ с единой структурой ошибки."""
    error = ErrorResponse(detail=detail)

    return JSONResponse(
        status_code=status_code,
        content=error.model_dump(),
        headers=headers,
    )


async def handle_app_error(
    request: Request,
    exc: AppError,
) -> JSONResponse:
    """Преобразует доменные исключения в HTTP-ошибки."""
    status_code = 400

    if isinstance(exc, BookingNotFoundError):
        status_code = 404
    elif isinstance(
        exc,
        (TableUnavailableError, CancellationError),
    ):
        status_code = 409

    return make_error_response(
        status_code=status_code,
        detail=str(exc),
    )


async def handle_validation_error(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Возвращает ошибки валидации в человекочитаемом формате."""
    messages: list[str] = []

    for error in exc.errors():
        location = (
            ".".join(
                str(part)
                for part in error["loc"]
                if part not in {"body", "query", "path"}
            )
            or "body"
        )

        messages.append(f"{location}: {error['msg']}")

    return make_error_response(
        status_code=422,
        detail="; ".join(messages),
    )


async def handle_integrity_error(
    request: Request,
    exc: IntegrityError,
) -> JSONResponse:
    """Обрабатывает нарушение ограничений базы данных."""
    logger.warning("Нарушено ограничение целостности базы данных.")

    return make_error_response(
        status_code=409,
        detail="Операция нарушает ограничения базы данных.",
    )


async def handle_http_error(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Сохраняет единый формат HTTP-ошибок и их заголовки."""
    detail = (
        exc.detail
        if isinstance(exc.detail, str)
        else "Не удалось выполнить HTTP-запрос."
    )

    return make_error_response(
        status_code=exc.status_code,
        detail=detail,
        headers=exc.headers,
    )


async def handle_unexpected_error(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Обрабатывает непредвиденные внутренние ошибки."""
    logger.error(
        "Необработанное исключение: %s\n%s",
        type(exc).__name__,
        "".join(format_tb(exc.__traceback__)),
    )

    return make_error_response(
        status_code=500,
        detail="Внутренняя ошибка сервера.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Регистрирует глобальные обработчики исключений."""
    app.add_exception_handler(
        AppError,
        handle_app_error,
    )
    app.add_exception_handler(
        RequestValidationError,
        handle_validation_error,
    )
    app.add_exception_handler(
        IntegrityError,
        handle_integrity_error,
    )
    app.add_exception_handler(
        StarletteHTTPException,
        handle_http_error,
    )
    app.add_exception_handler(
        Exception,
        handle_unexpected_error,
    )
