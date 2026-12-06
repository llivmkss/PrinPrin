"""Создание веб-приложения FastAPI."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from marusya.api.demo import configure_demo
from marusya.api.routers.admin import bookings_router as admin_bookings_router
from marusya.api.routers.admin import occupancy_router as admin_occupancy_router
from marusya.api.routers.bookings import router as bookings_router
from marusya.api.routers.restaurant import router as restaurant_router
from marusya.api.routers.tables import router as tables_router
from marusya.errors import AppError
from marusya.errors import BookingNotFoundError
from marusya.errors import CancellationError
from marusya.errors import TableUnavailableError
from marusya.web.routes import router as web_router

STATIC_DIRECTORY = Path(__file__).resolve().parents[1] / "web" / "static"

API_PREFIX = "/api/v1"

TAGS_METADATA = [
    {
        "name": "Ресторан",
        "description": "Основная информация о ресторане «Маруся».",
    },
    {
        "name": "Столики",
        "description": "Поиск свободных столиков по времени и числу гостей.",
    },
    {
        "name": "Бронирования",
        "description": "Создание, просмотр и отмена бронирований клиентом.",
    },
    {
        "name": "Администратор",
        "description": "Защищённые операции просмотра бронирований и занятости.",
    },
]


def create_app(*, demo_mode: bool | None = None) -> FastAPI:
    """Создаёт веб-приложение и подключает маршруты."""
    app = FastAPI(
        title="Маруся — система бронирования столиков",
        description=(
            "REST API ресторана «Маруся» для поиска свободных столиков, "
            "создания и отмены бронирований, а также просмотра занятости "
            "столиков администратором."
        ),
        version="1.0.0",
        openapi_tags=TAGS_METADATA,
    )

    if demo_mode is None:
        demo_mode = os.getenv("MARUSYA_DEMO_MODE") == "1"

    app.state.demo_mode = demo_mode

    api_routers = (
        restaurant_router,
        tables_router,
        bookings_router,
        admin_bookings_router,
        admin_occupancy_router,
    )

    for api_router in api_routers:
        app.include_router(
            api_router,
            prefix=API_PREFIX,
        )
        app.include_router(
            api_router,
            prefix="/api",
            include_in_schema=False,
        )

    app.include_router(web_router)

    app.mount(
        "/static",
        StaticFiles(directory=STATIC_DIRECTORY),
        name="static",
    )

    @app.exception_handler(AppError)
    def handle_app_error(
        request: Request,
        exc: AppError,
    ) -> JSONResponse:
        """Преобразует ошибки предметной области в HTTP-ответы."""
        status_code = 400

        if isinstance(exc, BookingNotFoundError):
            status_code = 404
        elif isinstance(exc, (TableUnavailableError, CancellationError)):
            status_code = 409

        return JSONResponse(
            status_code=status_code,
            content={"detail": str(exc)},
        )

    if demo_mode:
        configure_demo(app)

    return app


app = create_app()
