"""Тесты версионирования API и обратной совместимости."""

from datetime import datetime
from unittest import TestCase

from fastapi.testclient import TestClient

from marusya.api.dependencies import get_booking_service
from marusya.api.main import create_app
from marusya.models import BookingStatus
from marusya.models import Table
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.services import BookingService


class TestApiStructure(TestCase):
    """Проверяет структуру и версионирование REST API."""

    def setUp(self) -> None:
        """Создаёт изолированное тестовое приложение."""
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

    def test_openapi_contains_versioned_routes(self) -> None:
        """Спецификация содержит только документированные маршруты v1."""
        response = self.client.get("/openapi.json")

        self.assertEqual(response.status_code, 200)

        paths = response.json()["paths"]

        expected = {
            "/api/v1/restaurant": {"get"},
            "/api/v1/tables/available": {"get"},
            "/api/v1/bookings": {"post"},
            "/api/v1/bookings/{booking_id}": {"get"},
            "/api/v1/bookings/{booking_id}/cancel": {"post"},
            "/api/v1/admin/bookings": {"get"},
            "/api/v1/admin/bookings/{booking_id}": {"get"},
            "/api/v1/admin/occupancy": {"get"},
        }

        self.assertEqual(set(paths), set(expected))

        for path, methods in expected.items():
            with self.subTest(path=path):
                self.assertEqual(set(paths[path]), methods)

    def test_openapi_contains_resource_tags(self) -> None:
        """Роутеры сгруппированы по ресурсам и административным операциям."""
        schema = self.client.get("/openapi.json").json()

        tags = {tag["name"] for tag in schema["tags"]}

        self.assertEqual(
            tags,
            {
                "Ресторан",
                "Столики",
                "Бронирования",
                "Администратор",
            },
        )

        cases = (
            ("/api/v1/restaurant", "get", "Ресторан"),
            ("/api/v1/tables/available", "get", "Столики"),
            ("/api/v1/bookings", "post", "Бронирования"),
            ("/api/v1/admin/bookings", "get", "Администратор"),
            ("/api/v1/admin/occupancy", "get", "Администратор"),
        )

        for path, method, tag in cases:
            with self.subTest(path=path):
                operation = schema["paths"][path][method]
                self.assertEqual(operation["tags"], [tag])

    def test_api_versions_share_booking_data(self) -> None:
        """Старые и новые адреса работают с одним хранилищем."""
        created = self.client.post(
            "/api/v1/bookings",
            json={
                "table_number": 1,
                "start": "2030-05-12T19:00:00",
                "guests": 2,
                "customer_name": "Анна",
                "customer_phone": "+79991234567",
            },
        )

        self.assertEqual(created.status_code, 201)

        booking_id = created.json()["id"]

        legacy = self.client.get(f"/api/bookings/{booking_id}")
        self.assertEqual(legacy.status_code, 200)
        self.assertEqual(legacy.json(), created.json())

        cancelled = self.client.post(f"/api/bookings/{booking_id}/cancel")
        self.assertEqual(cancelled.status_code, 200)

        result = self.client.get(f"/api/v1/bookings/{booking_id}")

        self.assertEqual(result.status_code, 200)
        self.assertEqual(
            result.json()["status"],
            BookingStatus.CANCELLED.value,
        )

    def test_admin_requires_authentication_in_both_versions(self) -> None:
        """Версионирование не позволяет обойти авторизацию."""
        for prefix in ("/api", "/api/v1"):
            with self.subTest(prefix=prefix):
                response = self.client.get(f"{prefix}/admin/bookings")

                self.assertEqual(response.status_code, 401)
                self.assertIn(
                    "Basic",
                    response.headers["WWW-Authenticate"],
                )
