"""Проверки соответствия ответов API контрактам OpenAPI."""

from datetime import datetime
from unittest import TestCase

from fastapi.testclient import TestClient
from pydantic import BaseModel

from marusya.api.dependencies import get_booking_service
from marusya.api.main import create_app
from marusya.dtos.errors import ErrorResponse
from marusya.dtos.responses import BookingResponse
from marusya.dtos.responses import RestaurantResponse
from marusya.dtos.responses import TableOccupancyResponse
from marusya.dtos.responses import TableResponse
from marusya.models import Table
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.seed import ADMIN_LOGIN
from marusya.seed import ADMIN_PASSWORD
from marusya.services import BookingService

PREFIX = "/api/v1"
BOOKING_PATH = f"{PREFIX}/bookings"
BOOKING_ITEM = f"{BOOKING_PATH}/{{booking_id}}"
CANCEL_PATH = f"{BOOKING_ITEM}/cancel"
ADMIN_PATH = f"{PREFIX}/admin/bookings"
ADMIN_ITEM = f"{ADMIN_PATH}/{{booking_id}}"
OCCUPANCY_PATH = f"{PREFIX}/admin/occupancy"


class TestOpenApiContracts(TestCase):
    """Сравнивает реальные ответы с документированными контрактами."""

    def setUp(self) -> None:
        """Создаёт изолированное приложение с фиксированным временем."""
        self.app = create_app(demo_mode=True)

        service = BookingService(
            InMemoryTableRepository(
                [
                    Table(
                        number=1,
                        capacity=4,
                        zone="Основной зал",
                    ),
                ]
            ),
            InMemoryBookingRepository(),
            clock=lambda: datetime(2030, 5, 12, 18, 0),
        )

        self.app.dependency_overrides[get_booking_service] = lambda: service

        self.client = TestClient(self.app)
        self.addCleanup(self.app.dependency_overrides.clear)
        self.addCleanup(self.client.close)

        response = self.client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)

        self.schema = response.json()
        self.auth = (ADMIN_LOGIN, ADMIN_PASSWORD)

    @staticmethod
    def booking_data() -> dict[str, str | int]:
        """Возвращает корректный запрос на создание бронирования."""
        return {
            "table_number": 1,
            "start": "2030-05-12T19:00:00",
            "guests": 2,
            "customer_name": "Анна",
            "customer_phone": "+79991234567",
        }

    def check_response(
        self,
        method: str,
        path: str,
        status: int,
        model: type[BaseModel] = ErrorResponse,
        *,
        schema_path: str | None = None,
        many: bool = False,
        **kwargs: object,
    ) -> object:
        """Сравнивает HTTP-ответ с описанной схемой и DTO."""
        response = self.client.request(
            method,
            path,
            **kwargs,
        )

        self.assertEqual(response.status_code, status)

        operation = self.schema["paths"][schema_path or path][method.lower()]

        documented = operation["responses"][str(status)]
        schema = documented["content"]["application/json"]["schema"]

        reference = f"#/components/schemas/{model.__name__}"

        data = response.json()

        if many:
            self.assertEqual(schema["type"], "array")
            self.assertEqual(schema["items"]["$ref"], reference)
            self.assertIsInstance(data, list)

            for item in data:
                validated = model.model_validate(item)
                self.assertEqual(
                    item,
                    validated.model_dump(mode="json"),
                )
        else:
            self.assertEqual(schema["$ref"], reference)
            self.assertIsInstance(data, dict)

            validated = model.model_validate(data)

            self.assertEqual(
                data,
                validated.model_dump(mode="json"),
            )

        return data

    def create_booking(self) -> int:
        """Создаёт бронирование и возвращает его идентификатор."""
        data = self.check_response(
            "POST",
            BOOKING_PATH,
            201,
            BookingResponse,
            json=self.booking_data(),
        )

        booking = BookingResponse.model_validate(data)

        return booking.id

    def test_public_success_responses_match_openapi(self) -> None:
        """Успешные клиентские ответы соответствуют документации."""
        self.check_response(
            "GET",
            f"{PREFIX}/restaurant",
            200,
            RestaurantResponse,
        )

        self.check_response(
            "GET",
            f"{PREFIX}/tables/available",
            200,
            TableResponse,
            many=True,
            params={
                "start": "2030-05-12T19:00:00",
                "guests": 2,
            },
        )

        booking_id = self.create_booking()

        self.check_response(
            "GET",
            f"{BOOKING_PATH}/{booking_id}",
            200,
            BookingResponse,
            schema_path=BOOKING_ITEM,
        )

        self.check_response(
            "POST",
            f"{BOOKING_PATH}/{booking_id}/cancel",
            200,
            BookingResponse,
            schema_path=CANCEL_PATH,
        )

    def test_admin_success_responses_match_openapi(self) -> None:
        """Административные ответы соответствуют документированным DTO."""
        booking_id = self.create_booking()

        self.check_response(
            "GET",
            ADMIN_PATH,
            200,
            BookingResponse,
            many=True,
            auth=self.auth,
        )

        self.check_response(
            "GET",
            f"{ADMIN_PATH}/{booking_id}",
            200,
            BookingResponse,
            schema_path=ADMIN_ITEM,
            auth=self.auth,
        )

        self.check_response(
            "GET",
            OCCUPANCY_PATH,
            200,
            TableOccupancyResponse,
            many=True,
            params={"day": "2030-05-12"},
            auth=self.auth,
        )

    def test_public_errors_match_openapi(self) -> None:
        """Предусмотренные клиентские ошибки соответствуют ErrorResponse."""
        self.check_response(
            "GET",
            f"{PREFIX}/tables/available",
            422,
            params={
                "start": "2030-05-12T19:00:00",
                "guests": 0,
            },
        )

        self.check_response(
            "GET",
            f"{PREFIX}/tables/available",
            400,
            params={
                "start": "2030-05-12T17:00:00",
                "guests": 2,
            },
        )

        self.check_response(
            "POST",
            BOOKING_PATH,
            422,
            json={**self.booking_data(), "guests": 0},
        )

        self.check_response(
            "POST",
            BOOKING_PATH,
            400,
            json={
                **self.booking_data(),
                "start": "2030-05-12T17:00:00",
            },
        )

        booking_id = self.create_booking()

        self.check_response(
            "POST",
            BOOKING_PATH,
            409,
            json=self.booking_data(),
        )

        for value, status in ((999, 404), (0, 422)):
            with self.subTest(value=value, status=status):
                self.check_response(
                    "GET",
                    f"{BOOKING_PATH}/{value}",
                    status,
                    schema_path=BOOKING_ITEM,
                )

                self.check_response(
                    "POST",
                    f"{BOOKING_PATH}/{value}/cancel",
                    status,
                    schema_path=CANCEL_PATH,
                )

        self.check_response(
            "POST",
            f"{BOOKING_PATH}/{booking_id}/cancel",
            200,
            BookingResponse,
            schema_path=CANCEL_PATH,
        )

        self.check_response(
            "POST",
            f"{BOOKING_PATH}/{booking_id}/cancel",
            409,
            schema_path=CANCEL_PATH,
        )

    def test_admin_errors_match_openapi(self) -> None:
        """Административные ошибки соответствуют контрактам."""
        self.check_response(
            "GET",
            ADMIN_PATH,
            401,
        )

        self.check_response(
            "GET",
            f"{ADMIN_PATH}/1",
            401,
            schema_path=ADMIN_ITEM,
        )

        self.check_response(
            "GET",
            OCCUPANCY_PATH,
            401,
            params={"day": "2030-05-12"},
        )

        self.check_response(
            "GET",
            f"{ADMIN_PATH}/999",
            404,
            schema_path=ADMIN_ITEM,
            auth=self.auth,
        )

        self.check_response(
            "GET",
            f"{ADMIN_PATH}/0",
            422,
            schema_path=ADMIN_ITEM,
            auth=self.auth,
        )

        self.check_response(
            "GET",
            OCCUPANCY_PATH,
            422,
            params={"day": "invalid"},
            auth=self.auth,
        )

    def test_documentation_pages_are_available(self) -> None:
        """Swagger UI, ReDoc и OpenAPI JSON доступны."""
        for path in ("/docs", "/redoc"):
            with self.subTest(path=path):
                response = self.client.get(path)

                self.assertEqual(response.status_code, 200)
                self.assertIn(
                    "text/html",
                    response.headers["content-type"],
                )
                self.assertIn("/openapi.json", response.text)

        response = self.client.get("/openapi.json")

        self.assertEqual(response.status_code, 200)
        self.assertIn("openapi", response.json())
        self.assertIn("paths", response.json())
        self.assertIn("components", response.json())
