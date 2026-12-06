"""Общие примеры и описания ответов OpenAPI."""

from marusya.dtos.errors import ErrorResponse

TABLE_EXAMPLE = {
    "number": 3,
    "capacity": 4,
    "zone": "Основной зал",
    "is_available": True,
}

BOOKING_EXAMPLE = {
    "id": 1,
    "table_number": 3,
    "guests": 2,
    "start": "2030-05-12T19:00:00",
    "end": "2030-05-12T21:00:00",
    "customer_name": "Анна",
    "customer_phone": "+79991234567",
    "status": "активно",
}


def response_example(example: object) -> dict[str, object]:
    """Формирует пример JSON-ответа для документации."""
    return {
        "content": {
            "application/json": {
                "example": example,
            },
        },
    }


def error_response(
    description: str,
    detail: str,
) -> dict[str, object]:
    """Формирует описание ошибки с общей моделью ErrorResponse."""
    return {
        "model": ErrorResponse,
        "description": description,
        **response_example({"detail": detail}),
    }
