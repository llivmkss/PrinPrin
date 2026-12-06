"""Схема ответа API при возникновении ошибки."""

from pydantic import BaseModel
from pydantic import Field


class ErrorResponse(BaseModel):
    """Единый формат ошибки REST API."""

    detail: str = Field(
        description="Человекочитаемое описание причины ошибки.",
        examples=[
            "Бронирование не найдено.",
            "Выбранный столик недоступен.",
        ],
    )
