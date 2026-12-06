"""HTTP-маршруты поиска доступных столиков."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Query

from marusya.api.dependencies import get_booking_service
from marusya.api.openapi import TABLE_EXAMPLE
from marusya.api.openapi import error_response
from marusya.api.openapi import response_example
from marusya.dtos.requests import AvailableTablesRequest
from marusya.dtos.responses import TableResponse
from marusya.services import BookingService

router = APIRouter(
    prefix="/tables",
    tags=["Столики"],
)


@router.get(
    "/available",
    response_model=list[TableResponse],
    summary="Найти свободные столики",
    description=(
        "Возвращает доступные столики на указанную дату и время "
        "с учётом количества гостей и существующих бронирований. "
        "Продолжительность бронирования составляет два часа. "
        "Дата и время не могут быть в прошлом. "
        "Если подходящих столиков нет, возвращается пустой список."
    ),
    response_description="Список доступных столиков",
    responses={
        200: response_example([TABLE_EXAMPLE]),
        400: error_response(
            "Нарушение бизнес-правил поиска",
            "Дата и время бронирования не могут быть в прошлом.",
        ),
        422: error_response(
            "Некорректные параметры поиска",
            "guests: Input should be greater than 0",
        ),
    },
)
def get_available_tables(
    params: Annotated[AvailableTablesRequest, Query()],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> list[TableResponse]:
    """Ищет свободные столики на выбранное время."""
    tables = service.find_available_tables(
        start=params.start,
        guests=params.guests,
    )

    return [TableResponse.model_validate(table) for table in tables]
