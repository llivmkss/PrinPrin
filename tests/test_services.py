"""Модульные тесты сервисов бронирования и аутентификации."""

from datetime import datetime
from datetime import timedelta
from unittest import TestCase

from marusya.errors import AuthenticationError
from marusya.errors import TableUnavailableError
from marusya.errors import ValidationError
from marusya.models import BOOKING_DURATION
from marusya.models import Admin
from marusya.models import Booking
from marusya.models import BookingStatus
from marusya.models import Table
from marusya.repositories import InMemoryAdminRepository
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.security import PasswordHasher
from marusya.services import AuthService
from marusya.services import BookingService

START = datetime(2030, 5, 12, 19, 0)


class TestBookingService(TestCase):
    """Проверяет бизнес-логику сервиса бронирования."""

    def setUp(self) -> None:
        """Создаёт независимые хранилища и управляемое время."""
        self.now = START - timedelta(hours=1)
        self.tables = InMemoryTableRepository(
            [
                Table(number=1, capacity=2, zone="Основной зал"),
                Table(number=2, capacity=4, zone="У окна"),
                Table(
                    number=3,
                    capacity=6,
                    zone="Терраса",
                    is_available=False,
                ),
            ]
        )
        self.bookings = InMemoryBookingRepository()
        self.service = BookingService(
            self.tables,
            self.bookings,
            clock=lambda: self.now,
        )

    def book(
        self,
        table_number: int = 1,
        start: datetime = START,
        guests: int = 2,
    ) -> Booking:
        """Создаёт бронирование с заданными параметрами."""
        return self.service.create_booking(
            table_number=table_number,
            start=start,
            guests=guests,
            customer_name="Анна",
            customer_phone="+79991234567",
        )

    def test_find_tables_capacity_boundaries(self) -> None:
        """Проверяет поиск столиков на границах вместимости."""
        cases = (
            (1, [1, 2]),
            (2, [1, 2]),
            (3, [2]),
            (4, [2]),
            (5, []),
        )

        for guests, expected in cases:
            with self.subTest(guests=guests):
                result = self.service.find_available_tables(
                    START,
                    guests,
                )

                self.assertEqual(
                    [table.number for table in result],
                    expected,
                )

    def test_find_tables_with_empty_repository(self) -> None:
        """Поиск в пустом хранилище возвращает пустой список."""
        service = BookingService(
            InMemoryTableRepository([]),
            self.bookings,
            clock=lambda: self.now,
        )

        result = service.find_available_tables(START, 2)

        self.assertEqual(result, [])

    def test_create_booking_exceeding_capacity(self) -> None:
        """Нельзя забронировать столик с недостаточной вместимостью."""
        with self.assertRaises(TableUnavailableError):
            self.book(table_number=1, guests=3)

        self.assertEqual(self.bookings.list_all(), [])

    def test_create_booking_for_missing_table(self) -> None:
        """Нельзя забронировать несуществующий столик."""
        with self.assertRaises(TableUnavailableError):
            self.book(table_number=999)

        self.assertEqual(self.bookings.list_all(), [])

    def test_create_booking_at_current_time(self) -> None:
        """Бронирование ровно на текущее время допустимо."""
        booking = self.book(start=self.now)

        self.assertEqual(booking.start, self.now)
        self.assertIs(booking.status, BookingStatus.ACTIVE)

    def test_create_booking_in_the_past(self) -> None:
        """Даже минимальное отклонение в прошлое недопустимо."""
        past = self.now - timedelta(microseconds=1)

        with self.assertRaises(ValidationError):
            self.book(start=past)

        self.assertEqual(self.bookings.list_all(), [])

    def test_partial_booking_conflicts(self) -> None:
        """Частично пересекающиеся бронирования запрещены."""
        original = self.book()
        offsets = (-30, 30, 60, 119)

        for minutes in offsets:
            with (
                self.subTest(minutes=minutes),
                self.assertRaises(TableUnavailableError),
            ):
                self.book(
                    start=START + timedelta(minutes=minutes),
                )

        self.assertEqual(self.bookings.list_all(), [original])

    def test_different_tables_can_be_booked_at_same_time(self) -> None:
        """Разные столики можно забронировать одновременно."""
        first = self.book(table_number=1)

        second = self.book(table_number=2)

        self.assertNotEqual(first.id, second.id)
        self.assertEqual(first.start, second.start)
        self.assertEqual(len(self.bookings.list_all()), 2)

    def test_cancelled_booking_releases_table(self) -> None:
        """После отмены столик снова доступен для бронирования."""
        original = self.book()
        self.service.cancel_booking(original.id)

        available = self.service.find_available_tables(START, 2)
        replacement = self.book()

        self.assertIn(1, [table.number for table in available])
        self.assertNotEqual(original.id, replacement.id)
        self.assertIs(
            self.service.get_booking(original.id).status,
            BookingStatus.CANCELLED,
        )
        self.assertIs(replacement.status, BookingStatus.ACTIVE)
        self.assertEqual(len(self.bookings.list_all()), 2)

    def test_cancel_booking_just_before_expiration(self) -> None:
        """Бронь можно отменить непосредственно перед окончанием."""
        booking = self.book()
        self.now = booking.end - timedelta(microseconds=1)

        cancelled = self.service.cancel_booking(booking.id)

        self.assertIs(cancelled.status, BookingStatus.CANCELLED)
        self.assertEqual(
            self.bookings.get(booking.id),
            cancelled,
        )

    def test_list_bookings_sorted_including_cancelled(self) -> None:
        """Список отсортирован по времени и содержит отменённые брони."""
        late = self.book(start=START + BOOKING_DURATION)
        early = self.book(start=START)
        cancelled = self.service.cancel_booking(late.id)

        result = self.service.list_bookings()

        self.assertEqual(result, [early, cancelled])

    def test_occupancy_filters_and_sorts_bookings(self) -> None:
        """Занятость содержит только действующие брони выбранного дня."""
        late = self.book(start=START + BOOKING_DURATION)
        early = self.book(start=START)
        cancelled = self.book(
            table_number=2,
            start=START,
        )
        self.service.cancel_booking(cancelled.id)
        self.book(
            table_number=2,
            start=START + timedelta(days=1),
        )

        result = self.service.occupancy_for_date(START.date())
        by_table = {occupancy.table.number: occupancy.bookings for occupancy in result}

        self.assertEqual(
            by_table,
            {
                1: [early, late],
                2: [],
                3: [],
            },
        )

    def test_occupancy_includes_booking_crossing_midnight(self) -> None:
        """Бронь, переходящая через полночь, учитывается на следующий день."""
        start = START.replace(hour=23)
        booking = self.book(start=start)
        next_day = (START + timedelta(days=1)).date()

        result = self.service.occupancy_for_date(next_day)
        by_table = {occupancy.table.number: occupancy.bookings for occupancy in result}

        self.assertEqual(by_table[1], [booking])


class TestAuthService(TestCase):
    """Проверяет аутентификацию администратора."""

    def setUp(self) -> None:
        """Создаёт тестового администратора с хешированным паролем."""
        self.hasher = PasswordHasher()
        self.admin = Admin(
            login="admin",
            password_hash=self.hasher.make_hash("test-password"),
        )
        self.service = AuthService(
            InMemoryAdminRepository([self.admin]),
            self.hasher,
        )

    def test_login_accepts_surrounding_spaces(self) -> None:
        """Пробелы по краям логина удаляются перед проверкой."""
        for login in ("admin", " admin", "admin ", "  admin  "):
            with self.subTest(login=login):
                result = self.service.login(
                    login,
                    "test-password",
                )

                self.assertEqual(result, self.admin)

    def test_login_rejects_invalid_credentials(self) -> None:
        """Неправильные учётные данные вызывают исключение."""
        cases = (
            ("admin", "wrong-password"),
            ("unknown", "test-password"),
            ("", "test-password"),
            ("   ", "test-password"),
            ("admin", ""),
        )

        for login, password in cases:
            with (
                self.subTest(login=login, password=password),
                self.assertRaises(AuthenticationError),
            ):
                self.service.login(login, password)

    def test_login_with_empty_repository(self) -> None:
        """В пустом хранилище авторизация невозможна."""
        service = AuthService(
            InMemoryAdminRepository([]),
            self.hasher,
        )

        with self.assertRaises(AuthenticationError):
            service.login("admin", "test-password")
