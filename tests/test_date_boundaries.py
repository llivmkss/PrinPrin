"""Проверки пограничных значений даты и времени."""

from datetime import date
from datetime import datetime
from datetime import timedelta
from unittest import TestCase

from fastapi.testclient import TestClient

from marusya.api.dependencies import get_booking_service
from marusya.api.main import create_app
from marusya.dtos.errors import ErrorResponse
from marusya.errors import ValidationError
from marusya.models import BOOKING_DURATION
from marusya.models import Table
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.seed import ADMIN_LOGIN
from marusya.seed import ADMIN_PASSWORD
from marusya.services import BookingService

MAX_START = datetime.max - BOOKING_DURATION


class TestDateBoundaries(TestCase):
    """Проверяет допустимые границы дат в сервисе и REST API."""

    def setUp(self) -> None:
        """Создаёт изолированное приложение с управляемым временем."""
        self.tables = InMemoryTableRepository(
            [
                Table(
                    number=1,
                    capacity=4,
                    zone="Основной зал",
                ),
            ],
        )

        self.bookings = InMemoryBookingRepository()

        self.service = BookingService(
            self.tables,
            self.bookings,
            clock=lambda: datetime(2030, 5, 12, 18, 0),
        )

        self.app = create_app(demo_mode=True)

        self.app.dependency_overrides[get_booking_service] = lambda: self.service

        self.client = TestClient(self.app)

        self.addCleanup(self.app.dependency_overrides.clear)
        self.addCleanup(self.client.close)

    def test_service_rejects_booking_date_overflow(self) -> None:
        """Поиск и создание брони отклоняют слишком позднее время."""
        invalid_start = MAX_START + timedelta(microseconds=1)

        with self.assertRaises(ValidationError):
            self.service.find_available_tables(invalid_start, 2)

        with self.assertRaises(ValidationError):
            self.service.create_booking(
                table_number=1,
                start=invalid_start,
                guests=2,
                customer_name="Анна",
                customer_phone="+79991234567",
            )

        self.assertEqual(self.bookings.list_all(), [])

    def test_service_accepts_maximum_booking_start(self) -> None:
        """Последнее представимое время начала остаётся допустимым."""
        available = self.service.find_available_tables(
            MAX_START,
            2,
        )

        self.assertEqual(len(available), 1)

        booking = self.service.create_booking(
            table_number=1,
            start=MAX_START,
            guests=2,
            customer_name="Анна",
            customer_phone="+79991234567",
        )

        self.assertEqual(booking.end, datetime.max)

    def test_service_rejects_maximum_occupancy_date(self) -> None:
        """Максимальная дата отклоняется без переполнения."""
        with self.assertRaises(ValidationError):
            self.service.occupancy_for_date(date.max)

    def test_service_accepts_previous_occupancy_date(self) -> None:
        """Дата перед максимальной остаётся допустимой."""
        valid_day = date.max - timedelta(days=1)

        occupancies = self.service.occupancy_for_date(valid_day)

        self.assertEqual(len(occupancies), 1)
        self.assertEqual(occupancies[0].bookings, [])

    def test_public_api_rejects_booking_date_overflow(self) -> None:
        """Клиентский API возвращает 400 вместо ошибки 500."""
        invalid_start = "9999-12-31T23:00:00"

        search_response = self.client.get(
            "/api/v1/tables/available",
            params={
                "start": invalid_start,
                "guests": 2,
            },
        )

        create_response = self.client.post(
            "/api/v1/bookings",
            json={
                "table_number": 1,
                "start": invalid_start,
                "guests": 2,
                "customer_name": "Анна",
                "customer_phone": "+79991234567",
            },
        )

        for response in (search_response, create_response):
            with self.subTest(url=str(response.request.url)):
                self.assertEqual(response.status_code, 400)

                error = ErrorResponse.model_validate(response.json())

                self.assertIn(
                    "допустимый диапазон",
                    error.detail,
                )

        self.assertEqual(self.bookings.list_all(), [])

    def test_admin_api_rejects_occupancy_date_overflow(self) -> None:
        """Административный API возвращает документированную ошибку 400."""
        response = self.client.get(
            "/api/v1/admin/occupancy",
            params={"day": "9999-12-31"},
            auth=(ADMIN_LOGIN, ADMIN_PASSWORD),
        )

        self.assertEqual(response.status_code, 400)

        error = ErrorResponse.model_validate(response.json())

        self.assertIn("допустимый диапазон", error.detail)

        schema = self.client.get("/openapi.json").json()

        documented = schema["paths"]["/api/v1/admin/occupancy"]["get"]["responses"][
            "400"
        ]

        self.assertEqual(
            documented["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/ErrorResponse",
        )
