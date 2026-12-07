"""Тесты единого формата ошибок REST API."""

from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from marusya.api.dependencies import get_booking_service
from marusya.api.dependencies import get_session
from marusya.api.main import create_app
from marusya.dtos.errors import ErrorResponse
from marusya.models import Table
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.services import BookingService

API_PREFIX = "/api/v1"


class TestApiErrors(TestCase):
    """Проверяет HTTP-коды и структуру ответов при ошибках."""

    def setUp(self) -> None:
        """Создаёт приложение с изолированными зависимостями."""
        self.app = create_app(demo_mode=True)

        self.bookings = InMemoryBookingRepository()

        self.service = BookingService(
            InMemoryTableRepository(
                [
                    Table(
                        number=1,
                        capacity=4,
                        zone="Основной зал",
                    )
                ]
            ),
            self.bookings,
            clock=lambda: datetime(2030, 5, 12, 18, 0),
        )

        self.session = Mock()

        self.app.dependency_overrides[get_booking_service] = lambda: self.service
        self.app.dependency_overrides[get_session] = lambda: self.session

        self.client = TestClient(self.app)

        self.addCleanup(self.app.dependency_overrides.clear)
        self.addCleanup(self.client.close)

    @staticmethod
    def booking_data() -> dict[str, str | int]:
        """Возвращает корректные данные бронирования."""
        return {
            "table_number": 1,
            "start": "2030-05-12T19:00:00",
            "guests": 2,
            "customer_name": "Анна",
            "customer_phone": "+79991234567",
        }

    def assert_error(
        self,
        status_code: int,
        body: dict[str, object],
        expected_status: int,
    ) -> str:
        """Проверяет соответствие ответа единому контракту."""
        self.assertEqual(status_code, expected_status)
        self.assertEqual(set(body), {"detail"})
        self.assertIsInstance(body["detail"], str)

        error = ErrorResponse.model_validate(body)

        self.assertTrue(error.detail.strip())

        return error.detail

    def test_invalid_body_returns_string_detail(self) -> None:
        """Ошибки нескольких полей объединяются в строку."""
        data = self.booking_data()
        data["guests"] = 0
        data["customer_name"] = ""

        response = self.client.post(
            f"{API_PREFIX}/bookings",
            json=data,
        )

        detail = self.assert_error(
            response.status_code,
            response.json(),
            422,
        )

        self.assertIn("guests", detail)
        self.assertIn("customer_name", detail)
        self.session.commit.assert_not_called()

    def test_invalid_query_returns_string_detail(self) -> None:
        """Некорректный query-параметр возвращает 422."""
        response = self.client.get(
            f"{API_PREFIX}/tables/available",
            params={
                "start": "2030-05-12T19:00:00",
                "guests": 0,
            },
        )

        detail = self.assert_error(
            response.status_code,
            response.json(),
            422,
        )

        self.assertIn("guests", detail)

    def test_invalid_path_returns_string_detail(self) -> None:
        """Некорректный идентификатор в пути возвращает 422."""
        for booking_id in ("0", "-1", "abc"):
            with self.subTest(booking_id=booking_id):
                response = self.client.get(f"{API_PREFIX}/bookings/{booking_id}")

                detail = self.assert_error(
                    response.status_code,
                    response.json(),
                    422,
                )

                self.assertIn("booking_id", detail)

    def test_invalid_json_returns_string_detail(self) -> None:
        """Синтаксически некорректный JSON возвращает 422."""
        response = self.client.post(
            f"{API_PREFIX}/bookings",
            content='{"guests":',
            headers={
                "Content-Type": "application/json",
            },
        )

        self.assert_error(
            response.status_code,
            response.json(),
            422,
        )

        self.session.commit.assert_not_called()

    def test_business_validation_returns_400(self) -> None:
        """Бронирование в прошлом нарушает бизнес-правило."""
        data = self.booking_data()
        data["start"] = "2030-05-12T17:00:00"

        response = self.client.post(
            f"{API_PREFIX}/bookings",
            json=data,
        )

        self.assert_error(
            response.status_code,
            response.json(),
            400,
        )

        self.session.commit.assert_not_called()

    def test_missing_resource_returns_404(self) -> None:
        """Отсутствующие бронирования и маршруты имеют единый формат."""
        paths = (
            f"{API_PREFIX}/bookings/999",
            f"{API_PREFIX}/unknown",
        )

        for path in paths:
            with self.subTest(path=path):
                response = self.client.get(path)

                self.assert_error(
                    response.status_code,
                    response.json(),
                    404,
                )

    def test_booking_conflict_returns_409(self) -> None:
        """Повторное бронирование занятого столика возвращает 409."""
        first = self.client.post(
            f"{API_PREFIX}/bookings",
            json=self.booking_data(),
        )
        self.assertEqual(first.status_code, 201)

        second = self.client.post(
            f"{API_PREFIX}/bookings",
            json=self.booking_data(),
        )

        self.assert_error(
            second.status_code,
            second.json(),
            409,
        )

        self.session.commit.assert_called_once()

    def test_repeated_cancellation_returns_409(self) -> None:
        """Повторная отмена возвращает ошибку единого формата."""
        created = self.client.post(
            f"{API_PREFIX}/bookings",
            json=self.booking_data(),
        )
        self.assertEqual(created.status_code, 201)

        booking_id = created.json()["id"]
        url = f"{API_PREFIX}/bookings/{booking_id}/cancel"

        first = self.client.post(url)
        self.assertEqual(first.status_code, 200)

        self.session.commit.reset_mock()

        second = self.client.post(url)

        self.assert_error(
            second.status_code,
            second.json(),
            409,
        )

        self.session.commit.assert_not_called()

    def test_authentication_error_preserves_header(self) -> None:
        """Ошибка авторизации сохраняет заголовок HTTP Basic."""
        response = self.client.get(f"{API_PREFIX}/admin/bookings")

        self.assert_error(
            response.status_code,
            response.json(),
            401,
        )

        self.assertIn(
            "Basic",
            response.headers["WWW-Authenticate"],
        )

    def test_integrity_error_returns_safe_response(self) -> None:
        """Ошибка сохранения не раскрывает внутренние данные клиенту."""
        error = IntegrityError(
            "INSERT INTO bookings",
            {"customer_phone": "private-data"},
            RuntimeError("internal-database-error"),
        )

        with (
            patch.object(
                self.bookings,
                "add",
                side_effect=error,
            ) as repository_add,
            self.assertLogs(
                "marusya.api.errors",
                level="WARNING",
            ),
        ):
            response = self.client.post(
                f"{API_PREFIX}/bookings",
                json=self.booking_data(),
            )

        repository_add.assert_called_once()

        detail = self.assert_error(
            response.status_code,
            response.json(),
            409,
        )

        self.assertEqual(
            detail,
            "Операция нарушает ограничения базы данных.",
        )
        self.assertNotIn("INSERT", response.text)
        self.assertNotIn("private-data", response.text)
        self.assertNotIn(
            "internal-database-error",
            response.text,
        )
        self.assertEqual(self.bookings.list_all(), [])
        self.session.commit.assert_not_called()

    def test_unexpected_error_returns_safe_response(self) -> None:
        """Непредвиденная ошибка хранилища возвращает безопасный ответ 500."""
        with (
            TestClient(
                self.app,
                raise_server_exceptions=False,
            ) as client,
            patch.object(
                self.bookings,
                "get",
                side_effect=RuntimeError("internal-server-details"),
            ) as repository_get,
            self.assertLogs(
                "marusya.api.errors",
                level="ERROR",
            ),
        ):
            response = client.get(f"{API_PREFIX}/bookings/1")

        repository_get.assert_called_once_with(1)

        detail = self.assert_error(
            response.status_code,
            response.json(),
            500,
        )

        self.assertEqual(
            detail,
            "Внутренняя ошибка сервера.",
        )
        self.assertNotIn(
            "internal-server-details",
            response.text,
        )

    def test_legacy_api_uses_same_error_format(self) -> None:
        """Старый и новый API возвращают одинаковые ошибки."""
        for prefix in ("/api", API_PREFIX):
            with self.subTest(prefix=prefix):
                response = self.client.get(f"{prefix}/bookings/999")

                self.assert_error(
                    response.status_code,
                    response.json(),
                    404,
                )
