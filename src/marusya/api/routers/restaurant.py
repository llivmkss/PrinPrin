"""HTTP-маршруты информации о ресторане."""

from fastapi import APIRouter

from marusya.dtos.responses import RestaurantResponse
from marusya.seed import RESTAURANT

router = APIRouter(
    prefix="/restaurant",
    tags=["Ресторан"],
)


@router.get("", response_model=RestaurantResponse)
def get_restaurant() -> RestaurantResponse:
    """Возвращает информацию о ресторане."""
    return RestaurantResponse.model_validate(RESTAURANT)
