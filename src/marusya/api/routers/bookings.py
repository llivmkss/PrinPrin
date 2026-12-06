"""HTTP-маршруты создания, просмотра и отмены бронирований."""

from typing import Annotated

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Path
from sqlalchemy.orm import Session

from marusya.api.dependencies import get_booking_service
from marusya.api.dependencies import get_session
from marusya.api.openapi import BOOKING_EXAMPLE
from marusya.api.openapi import error_response
from marusya.api.openapi import response_example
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
    summary="Создать бронирование",
    description=(
        "Создаёт бронирование выбранного столика на два часа. "
        "Проверяет дату, вместимость и доступность столика, "
        "а также отсутствие пересекающихся бронирований. "
        "Имя и телефон клиента проходят валидацию и нормализацию. "
        "После успешного сохранения возвращается идентификатор брони, "
        "который клиент может использовать для просмотра и отмены."
    ),
    response_description="Бронирование успешно создано",
    responses={
        201: response_example(BOOKING_EXAMPLE),
        400: error_response(
            "Нарушение бизнес-правил бронирования",
            "Дата и время бронирования не могут быть в прошлом.",
        ),
        409: error_response(
            "Столик недоступен или возник конфликт сохранения",
            "Этот столик уже занят на выбранное время.",
        ),
        422: error_response(
            "Некорректные данные бронирования",
            "guests: Input should be greater than 0",
        ),
    },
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
    summary="Получить информацию о бронировании",
    description=(
        "Возвращает данные бронирования по его идентификатору, "
        "включая номер столика, время начала и окончания, "
        "контактные данные клиента и текущий статус. "
        "Отменённые бронирования также доступны для просмотра."
    ),
    response_description="Информация о бронировании",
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
            description="Уникальный идентификатор бронирования.",
            examples=[1],
        ),
    ],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    """Возвращает бронирование по идентификатору."""
    booking = service.get_booking(booking_id)

    return BookingResponse.model_validate(booking)


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    summary="Отменить бронирование",
    description=(
        "Позволяет клиенту отменить бронирование по идентификатору. "
        "Отмена возможна, если бронирование ещё активно "
        "и время его окончания не наступило. "
        "Запись не удаляется из базы данных: её статус изменяется "
        "на отменённый, а столик освобождается. "
        "Повторная отмена невозможна."
    ),
    response_description="Бронирование успешно отменено",
    responses={
        200: response_example(
            {
                **BOOKING_EXAMPLE,
                "status": "отменено",
            }
        ),
        404: error_response(
            "Бронирование не найдено",
            "Бронирование с таким идентификатором не найдено.",
        ),
        409: error_response(
            "Отмена невозможна или возник конфликт сохранения",
            "Это бронирование уже было отменено.",
        ),
        422: error_response(
            "Некорректный идентификатор бронирования",
            "booking_id: Input should be greater than 0",
        ),
    },
)
def cancel_booking(
    booking_id: Annotated[
        int,
        Path(
            gt=0,
            description="Идентификатор отменяемого бронирования.",
            examples=[1],
        ),
    ],
    service: Annotated[BookingService, Depends(get_booking_service)],
    session: Annotated[Session, Depends(get_session)],
) -> BookingResponse:
    """Отменяет бронирование по запросу клиента."""
    booking = service.cancel_booking(booking_id)

    response = BookingResponse.model_validate(booking)

    session.commit()

    return response
