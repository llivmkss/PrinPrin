"""Проверки изоляции зависимостей API и жизненного цикла сессии."""

from contextlib import contextmanager
from datetime import datetime
from unittest import TestCase
from unittest.mock import MagicMock
from unittest.mock import Mock
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from marusya.api.dependencies import get_booking_service
from marusya.api.dependencies import get_session
from marusya.api.main import create_app
from marusya.models import Table
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.services import BookingService

START = datetime(2030, 5, 12, 19, 0)
NOW = datetime(2030, 5, 12, 18, 0)


class TestApiIsolation(TestCase):
    """Проверяет независимость API от рабочей базы данных."""

    def setUp(self) -> None:
        """Запрещает обращение к рабочей БД и создаёт тестовый API."""
        patcher = patch(
            "marusya.api.dependencies.SessionFactory",
            side_effect=AssertionError(
                "Тест не должен обращаться к рабочей базе данных."
            ),
        )
        self.database_factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.database_factory.assert_not_called)

        self.client, self.session = self.make_client()

    def make_client(self) -> tuple[TestClient, Mock]:
        """Создаёт независимое приложение с тестовыми зависимостями."""
        tables = InMemoryTableRepository(
            [
                Table(
                    number=1,
                    capacity=4,
                    zone="Основной зал",
                ),
            ]
        )
        bookings = InMemoryBookingRepository()
        service = BookingService(
            tables,
            bookings,
            clock=lambda: NOW,
        )
        session = Mock(spec=Session)

        app = create_app(demo_mode=False)
        app.dependency_overrides[get_booking_service] = lambda: service
        app.dependency_overrides[get_session] = lambda: session

        self.addCleanup(app.dependency_overrides.clear)

        client = TestClient(app)
        self.addCleanup(client.close)

        return client, session

    @staticmethod
    def booking_data() -> dict[str, str | int]:
        """Возвращает корректные данные бронирования."""
        return {
            "table_number": 1,
            "start": START.isoformat(),
            "guests": 2,
            "customer_name": "Анна",
            "customer_phone": "+79991234567",
        }

    def test_read_requests_do_not_commit(self) -> None:
        """Операции чтения не подтверждают транзакцию."""
        created = self.client.post(
            "/api/bookings",
            json=self.booking_data(),
        )
        self.assertEqual(created.status_code, 201)

        booking_id = created.json()["id"]
        self.session.commit.reset_mock()

        restaurant = self.client.get("/api/restaurant")
        tables = self.client.get(
            "/api/tables/available",
            params={
                "start": START.isoformat(),
                "guests": 2,
            },
        )
        booking = self.client.get(f"/api/bookings/{booking_id}")

        self.assertEqual(restaurant.status_code, 200)
        self.assertEqual(tables.status_code, 200)
        self.assertEqual(booking.status_code, 200)
        self.session.commit.assert_not_called()

    def test_failed_second_cancellation_does_not_commit(self) -> None:
        """Повторная отмена не подтверждает новую транзакцию."""
        created = self.client.post(
            "/api/bookings",
            json=self.booking_data(),
        )
        self.assertEqual(created.status_code, 201)

        booking_id = created.json()["id"]
        url = f"/api/bookings/{booking_id}/cancel"

        first = self.client.post(url)
        self.assertEqual(first.status_code, 200)

        self.session.commit.reset_mock()

        second = self.client.post(url)

        self.assertEqual(second.status_code, 409)
        self.session.commit.assert_not_called()

    def test_separate_apps_do_not_share_bookings(self) -> None:
        """Разные приложения используют независимые хранилища."""
        other_client, other_session = self.make_client()

        created = self.client.post(
            "/api/bookings",
            json=self.booking_data(),
        )
        self.assertEqual(created.status_code, 201)

        booking_id = created.json()["id"]

        first = self.client.get(f"/api/bookings/{booking_id}")
        second = other_client.get(f"/api/bookings/{booking_id}")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 404)
        self.session.commit.assert_called_once()
        other_session.commit.assert_not_called()


class TestSessionLifecycle(TestCase):
    """Проверяет управление контекстом SQLAlchemy Session."""

    def setUp(self) -> None:
        """Создаёт замену настоящей сессии базы данных."""
        self.session = MagicMock(spec=Session)
        self.session.__enter__.return_value = self.session
        self.session.__exit__.return_value = False

    def test_session_context_exits_after_success(self) -> None:
        """Контекст сессии завершается после успешной операции."""
        with (
            patch(
                "marusya.api.dependencies.SessionFactory",
                return_value=self.session,
            ) as factory,
            contextmanager(get_session)() as received,
        ):
            self.assertIs(received, self.session)

        factory.assert_called_once_with()
        self.session.__enter__.assert_called_once_with()
        self.session.__exit__.assert_called_once_with(
            None,
            None,
            None,
        )

    def test_session_context_exits_after_exception(self) -> None:
        """Контекст сессии завершается даже при исключении."""
        error = RuntimeError("Тестовая ошибка")

        with (
            patch(
                "marusya.api.dependencies.SessionFactory",
                return_value=self.session,
            ) as factory,
            self.assertRaisesRegex(
                RuntimeError,
                "Тестовая ошибка",
            ),
            contextmanager(get_session)(),
        ):
            raise error

        factory.assert_called_once_with()
        self.session.__exit__.assert_called_once()

        arguments = self.session.__exit__.call_args.args

        self.assertIs(arguments[0], RuntimeError)
        self.assertIs(arguments[1], error)
        self.session.commit.assert_not_called()
