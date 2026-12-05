"""Тесты правил бронирования, которых нет в остальных тестах."""

from datetime import datetime
from unittest import TestCase

from marusya.errors import CancellationError
from marusya.errors import TableUnavailableError
from marusya.models import BOOKING_DURATION
from marusya.models import Booking
from marusya.models import BookingStatus
from marusya.models import Table
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository
from marusya.services import BookingService

START = datetime(2030, 5, 12, 19, 0)


class TestBookingRules(TestCase):
    """Проверяет правила BookingService без базы данных."""

    def setUp(self) -> None:
        """Создаёт сервис с двумя столиками и управляемыми часами."""
        tables = InMemoryTableRepository(
            [
                Table(number=1, capacity=2, zone="Основной зал"),
                Table(number=2, capacity=6, zone="Терраса", is_available=False),
            ]
        )
        self.now = datetime(2029, 1, 1, 12, 0)
        self.service = BookingService(
            tables,
            InMemoryBookingRepository(),
            clock=lambda: self.now,
        )

    def book(
        self,
        table_number: int = 1,
        start: datetime = START,
        guests: int = 2,
    ) -> Booking:
        """Создаёт тестовое бронирование."""
        return self.service.create_booking(
            table_number=table_number,
            start=start,
            guests=guests,
            customer_name="Анна",
            customer_phone="+79991234567",
        )

    def test_adjacent_bookings_do_not_conflict(self) -> None:
        """Бронь, начинающаяся в момент окончания другой, не конфликтует."""
        self.book(start=START)
        self.book(start=START + BOOKING_DURATION)

        self.assertEqual(len(self.service.list_bookings()), 2)

    def test_expired_booking_cannot_be_cancelled(self) -> None:
        """Когда срок брони истёк, отмена невозможна."""
        booking = self.book()

        self.now = START + BOOKING_DURATION

        with self.assertRaises(CancellationError):
            self.service.cancel_booking(booking.id)

        saved = self.service.get_booking(booking.id)

        self.assertIs(saved.status, BookingStatus.ACTIVE)

    def test_unavailable_table_is_not_offered(self) -> None:
        """Столик с признаком «недоступен» нельзя найти и забронировать."""
        self.assertEqual(self.service.find_available_tables(START, 5), [])

        with self.assertRaises(TableUnavailableError):
            self.book(table_number=2, guests=5)
