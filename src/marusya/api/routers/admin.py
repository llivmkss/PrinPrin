"""Защищённые HTTP-маршруты администратора ресторана."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Path
from fastapi import Query

from marusya.api.dependencies import get_booking_service
from marusya.api.dependencies import get_current_admin
from marusya.api.openapi import BOOKING_EXAMPLE
from marusya.api.openapi import TABLE_EXAMPLE
from marusya.api.openapi import error_response
from marusya.api.openapi import response_example
from marusya.dtos.requests import OccupancySearchRequest
from marusya.dtos.responses import BookingResponse
from marusya.dtos.responses import TableOccupancyResponse
from marusya.services import BookingService

AUTH_ERROR = {
    **error_response(
        "Требуется аутентификация администратора",
        "Неверный логин или пароль.",
    ),
    "headers": {
        "WWW-Authenticate": {
            "description": "Используемая схема аутентификации HTTP Basic.",
            "schema": {"type": "string"},
            "example": "Basic",
        },
    },
}

bookings_router = APIRouter(
    prefix="/admin/bookings",
    tags=["Администратор"],
    dependencies=[Depends(get_current_admin)],
    responses={401: AUTH_ERROR},
)

occupancy_router = APIRouter(
    prefix="/admin/occupancy",
    tags=["Администратор"],
    dependencies=[Depends(get_current_admin)],
    responses={401: AUTH_ERROR},
)


@bookings_router.get(
    "",
    response_model=list[BookingResponse],
    summary="Получить все бронирования",
    description=(
        "Возвращает администратору список всех бронирований, "
        "включая действующие и отменённые. "
        "Бронирования отсортированы по времени начала. "
        "Для доступа требуется аутентификация HTTP Basic."
    ),
    response_description="Список всех бронирований",
    responses={
        200: response_example([BOOKING_EXAMPLE]),
    },
)
def list_bookings(
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> list[BookingResponse]:
    """Возвращает список всех бронирований для администратора."""
    bookings = service.list_bookings()

    return [BookingResponse.model_validate(booking) for booking in bookings]


@bookings_router.get(
    "/{booking_id}",
    response_model=BookingResponse,
    summary="Просмотреть конкретное бронирование",
    description=(
        "Возвращает администратору подробную информацию "
        "о бронировании по его идентификатору. "
        "Операция предназначена только для просмотра данных. "
        "Для доступа требуется аутентификация HTTP Basic."
    ),
    response_description="Информация о выбранном бронировании",
    responses={
        200: response_example(BOOKING_EXAMPLE),
        404: error_response(
            "Бронирование не найдено",
            "Бронирование с таким идентификатором не найдено.",
        ),
        422: error_response(
            "Некорректный идентификатор бронирования",
            "booking_id: Input should be greater than 0",
        ),
    },
)
def get_booking(
    booking_id: Annotated[
        int,
        Path(
            gt=0,
            description="Идентификатор просматриваемого бронирования.",
            examples=[1],
        ),
    ],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    """Возвращает информацию о бронировании по идентификатору."""
    booking = service.get_booking(booking_id)

    return BookingResponse.model_validate(booking)


@occupancy_router.get(
    "",
    response_model=list[TableOccupancyResponse],
    summary="Получить занятость столиков",
    description=(
        "Возвращает список столиков и их действующих бронирований "
        "за выбранную дату. Отменённые бронирования не учитываются. "
        "Бронирования, пересекающие границу суток, также учитываются, "
        "если их интервал пересекается с выбранным днём. "
        "Дата должна позволять вычислить начало следующих суток. "
        "Для доступа требуется аутентификация HTTP Basic."
    ),
    response_description="Занятость столиков за выбранную дату",
    responses={
        200: response_example(
            [
                {
                    "table": TABLE_EXAMPLE,
                    "bookings": [BOOKING_EXAMPLE],
                }
            ]
        ),
        400: error_response(
            "Дата выходит за допустимый диапазон",
            "Дата просмотра занятости выходит за допустимый диапазон.",
        ),
        422: error_response(
            "Некорректная дата или отсутствующий параметр",
            "day: Field required",
        ),
    },
)
def get_occupancy(
    params: Annotated[OccupancySearchRequest, Query()],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> list[TableOccupancyResponse]:
    """Возвращает занятость столиков на выбранную дату."""
    occupancies = service.occupancy_for_date(params.day)

    return [
        TableOccupancyResponse.model_validate(occupancy) for occupancy in occupancies
    ]
