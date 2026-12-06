"""HTTP-маршруты поиска доступных столиков."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Query

from marusya.api.dependencies import get_booking_service
from marusya.dtos.requests import AvailableTablesRequest
from marusya.dtos.responses import TableResponse
from marusya.services import BookingService

router = APIRouter(
    prefix="/tables",
    tags=["Столики"],
)


@router.get("/available", response_model=list[TableResponse])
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
