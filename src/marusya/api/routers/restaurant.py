"""HTTP-маршруты информации о ресторане."""

from fastapi import APIRouter

from marusya.api.openapi import response_example
from marusya.dtos.responses import RestaurantResponse
from marusya.seed import RESTAURANT

router = APIRouter(
    prefix="/restaurant",
    tags=["Ресторан"],
)


@router.get(
    "",
    response_model=RestaurantResponse,
    summary="Получить информацию о ресторане",
    description=(
        "Возвращает название, адрес, время работы "
        "и контактный телефон ресторана «Маруся». "
        "Авторизация не требуется."
    ),
    response_description="Информация о ресторане",
    responses={
        200: response_example(
            {
                "name": "Маруся",
                "address": "г. Волгоград, ул. Аллея героев, 1",
                "opens_at": "09:00:00",
                "closes_at": "23:00:00",
                "phone": "+7 (8442) 59-59-24",
            }
        ),
    },
)
def get_restaurant() -> RestaurantResponse:
    """Возвращает информацию о ресторане."""
    return RestaurantResponse.model_validate(RESTAURANT)
