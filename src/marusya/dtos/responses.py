"""Схемы ответов веб-приложения ресторана «Маруся»."""

from datetime import time
from typing import Self

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import NaiveDatetime
from pydantic import model_validator

from marusya.models import BookingStatus


class DomainResponse(BaseModel):
    """Базовая схема для преобразования объектов предметной области."""

    model_config = ConfigDict(from_attributes=True)


class RestaurantResponse(DomainResponse):
    """Информация о ресторане."""

    name: str = Field(
        description="Название ресторана.",
        examples=["Маруся"],
    )
    address: str = Field(
        description="Адрес ресторана.",
        examples=["г. Волгоград, ул. Аллея героев, 1"],
    )
    opens_at: time = Field(
        description="Время открытия ресторана.",
        examples=["09:00:00"],
    )
    closes_at: time = Field(
        description="Время закрытия ресторана.",
        examples=["23:00:00"],
    )
    phone: str = Field(
        description="Контактный телефон ресторана.",
        examples=["+7 (8442) 59-59-24"],
    )


class TableResponse(DomainResponse):
    """Информация о столике."""

    number: int = Field(
        gt=0,
        description="Уникальный положительный номер столика.",
        examples=[3],
    )
    capacity: int = Field(
        gt=0,
        description="Максимальное количество гостей за столиком.",
        examples=[4],
    )
    zone: str = Field(
        description="Зона расположения столика в ресторане.",
        examples=["Основной зал", "У окна", "Терраса"],
    )
    is_available: bool = Field(
        description=(
            "Разрешено ли бронирование столика. "
            "Не отражает его занятость на конкретное время."
        ),
        examples=[True, False],
    )


class BookingResponse(DomainResponse):
    """Информация о созданном или существующем бронировании."""

    id: int = Field(
        gt=0,
        description="Уникальный идентификатор бронирования.",
        examples=[1],
    )
    table_number: int = Field(
        gt=0,
        description="Номер забронированного столика.",
        examples=[3],
    )
    guests: int = Field(
        gt=0,
        description="Количество гостей.",
        examples=[2],
    )
    start: NaiveDatetime = Field(
        description=("Дата и время начала бронирования без указания часового пояса."),
        examples=["2030-05-12T19:00:00"],
    )
    end: NaiveDatetime = Field(
        description=(
            "Дата и время окончания бронирования "
            "без указания часового пояса. "
            "Рассчитывается приложением."
        ),
        examples=["2030-05-12T21:00:00"],
    )
    customer_name: str = Field(
        min_length=1,
        max_length=50,
        description="Имя клиента без лишних пробелов по краям.",
        examples=["Анна"],
    )
    customer_phone: str = Field(
        min_length=11,
        max_length=12,
        description=(
            "Нормализованный телефон клиента в формате +7XXXXXXXXXX или 8XXXXXXXXXX."
        ),
        examples=["+79991234567", "89991234567"],
    )
    status: BookingStatus = Field(
        description="Текущий статус бронирования.",
        examples=["активно", "отменено"],
    )

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        """Проверяет согласованность начала и окончания бронирования."""
        if self.end <= self.start:
            raise ValueError("Время окончания должно быть позже времени начала.")

        return self


class TableOccupancyResponse(DomainResponse):
    """Занятость столика и список его действующих бронирований."""

    table: TableResponse = Field(
        description="Столик, для которого отображается занятость.",
        examples=[
            {
                "number": 3,
                "capacity": 4,
                "zone": "Основной зал",
                "is_available": True,
            }
        ],
    )
    bookings: list[BookingResponse] = Field(
        description="Действующие бронирования столика за выбранный день.",
        examples=[
            [],
            [
                {
                    "id": 1,
                    "table_number": 3,
                    "guests": 2,
                    "start": "2030-05-12T19:00:00",
                    "end": "2030-05-12T21:00:00",
                    "customer_name": "Анна",
                    "customer_phone": "+79991234567",
                    "status": "активно",
                }
            ],
        ],
    )
