"""Проверки отклонения строк с нулевым символом."""

from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError as PydanticValidationError

from marusya.api.dependencies import get_auth_service
from marusya.api.dependencies import get_booking_service
from marusya.api.main import create_app
from marusya.dtos.errors import ErrorResponse
from marusya.dtos.requests import CreateBookingRequest
from marusya.errors import AuthenticationError
from marusya.errors import ValidationError
from marusya.models import Admin
from marusya.models import Booking
from marusya.models import Table
from marusya.repositories import InMemoryAdminRepository
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.security import PasswordHasher
from marusya.services import AuthService
from marusya.services import BookingService


class TestInputValidation(TestCase):
    """Проверяет валидацию строк до обращения к хранилищу."""

    def setUp(self) -> None:
        """Создаёт реальные сервисы с изолированными репозиториями."""
        self.bookings = InMemoryBookingRepository()
        self.booking_service = BookingService(
            InMemoryTableRepository([Table(1, 4, "Основной зал")]),
            self.bookings,
            clock=lambda: datetime(2030, 5, 12, 18, 0),
        )
        hasher = PasswordHasher()
        self.admins = InMemoryAdminRepository(
            [Admin("admin", hasher.make_hash("test-password"))]
        )
        self.auth_service = AuthService(self.admins, hasher)

        self.app = create_app(demo_mode=True)
        self.app.dependency_overrides[get_booking_service] = lambda: (
            self.booking_service
        )
        self.app.dependency_overrides[get_auth_service] = lambda: self.auth_service

        self.client = TestClient(self.app)
        self.addCleanup(self.app.dependency_overrides.clear)
        self.addCleanup(self.client.close)

    @staticmethod
    def booking_data(name: str) -> dict[str, str | int]:
        """Формирует данные бронирования с переданным именем."""
        return {
            "table_number": 1,
            "start": "2030-05-12T19:00:00",
            "guests": 2,
            "customer_name": name,
            "customer_phone": "+79991234567",
        }

    def test_domain_rejects_null_character_in_name(self) -> None:
        """Нулевой символ недопустим в любой позиции имени."""
        for name in ("\x00Анна", "Ан\x00на", "Анна\x00"):
            with (
                self.subTest(name=name),
                self.assertRaises(ValidationError),
            ):
                Booking.validate_name(name)

    def test_dto_rejects_null_character_in_name(self) -> None:
        """DTO применяет правило доменной модели."""
        with self.assertRaises(PydanticValidationError):
            CreateBookingRequest.model_validate(self.booking_data("Ан\x00на"))

    def test_booking_api_rejects_null_character_in_name(self) -> None:
        """Некорректное имя возвращает 422 без сохранения брони."""
        with patch.object(self.bookings, "add", wraps=self.bookings.add) as add:
            response = self.client.post(
                "/api/v1/bookings",
                json=self.booking_data("Ан\x00на"),
            )

        self.assertEqual(response.status_code, 422)
        error = ErrorResponse.model_validate(response.json())
        self.assertIn("customer_name", error.detail)
        add.assert_not_called()
        self.assertEqual(self.bookings.list_all(), [])

    def test_auth_service_rejects_null_character_before_lookup(self) -> None:
        """Некорректный логин не передаётся в репозиторий."""
        with patch.object(
            self.admins, "get_by_login", wraps=self.admins.get_by_login
        ) as lookup:
            for login in ("\x00admin", "ad\x00min", "admin\x00"):
                with (
                    self.subTest(login=login),
                    self.assertRaises(AuthenticationError),
                ):
                    self.auth_service.login(login, "test-password")

        lookup.assert_not_called()

    def test_admin_api_rejects_null_character_in_login(self) -> None:
        """HTTP Basic отклоняет некорректный логин с кодом 401."""
        with patch.object(
            self.admins, "get_by_login", wraps=self.admins.get_by_login
        ) as lookup:
            response = self.client.get(
                "/api/v1/admin/bookings",
                auth=("ad\x00min", "test-password"),
            )

        self.assertEqual(response.status_code, 401)
        error = ErrorResponse.model_validate(response.json())
        self.assertEqual(error.detail, "Неверный логин или пароль.")
        self.assertIn("Basic", response.headers["WWW-Authenticate"])
        lookup.assert_not_called()
