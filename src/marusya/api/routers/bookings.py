"""HTTP-маршруты создания, просмотра и отмены бронирований."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Path
from sqlalchemy.orm import Session

from marusya.api.dependencies import get_booking_service
from marusya.api.dependencies import get_session
from marusya.dtos.requests import CreateBookingRequest
from marusya.dtos.responses import BookingResponse
from marusya.services import BookingService

router = APIRouter(
    prefix="/bookings",
    tags=["Бронирования"],
)


@router.post(
    "",
    response_model=BookingResponse,
    status_code=201,
)
def create_booking(
    request: CreateBookingRequest,
    service: Annotated[BookingService, Depends(get_booking_service)],
    session: Annotated[Session, Depends(get_session)],
) -> BookingResponse:
    """Создаёт бронирование и сохраняет его в базе данных."""
    booking = service.create_booking(
        table_number=request.table_number,
        start=request.start,
        guests=request.guests,
        customer_name=request.customer_name,
        customer_phone=request.customer_phone,
    )

    response = BookingResponse.model_validate(booking)

    session.commit()

    return response


@router.get(
    "/{booking_id}",
    response_model=BookingResponse,
)
def get_booking(
    booking_id: Annotated[int, Path(gt=0)],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    """Возвращает бронирование по идентификатору."""
    booking = service.get_booking(booking_id)

    return BookingResponse.model_validate(booking)


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
)
def cancel_booking(
    booking_id: Annotated[int, Path(gt=0)],
    service: Annotated[BookingService, Depends(get_booking_service)],
    session: Annotated[Session, Depends(get_session)],
) -> BookingResponse:
    """Отменяет бронирование по запросу клиента."""
    booking = service.cancel_booking(booking_id)

    response = BookingResponse.model_validate(booking)

    session.commit()

    return response
