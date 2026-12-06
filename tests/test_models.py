"""Модульные тесты моделей предметной области."""

from datetime import datetime
from datetime import time
from datetime import timedelta
from unittest import TestCase

from marusya.errors import ValidationError
from marusya.models import Booking
from marusya.models import BookingStatus
from marusya.models import Restaurant
from marusya.models import Table


class TestTable(TestCase):
    """Проверяет корректность создания столиков."""

    def test_table_accepts_minimum_values(self) -> None:
        """Номер и вместимость столика могут быть равны единице."""
        table = Table(number=1, capacity=1, zone="Основной зал")

        self.assertEqual(table.number, 1)
        self.assertEqual(table.capacity, 1)

    def test_table_rejects_non_positive_number(self) -> None:
        """Нулевой и отрицательный номера столика недопустимы."""
        for number in (-1, 0):
            with (
                self.subTest(number=number),
                self.assertRaises(ValidationError),
            ):
                Table(
                    number=number,
                    capacity=4,
                    zone="Основной зал",
                )

    def test_table_rejects_non_positive_capacity(self) -> None:
        """Вместимость столика должна быть больше нуля."""
        for capacity in (-1, 0):
            with (
                self.subTest(capacity=capacity),
                self.assertRaises(ValidationError),
            ):
                Table(
                    number=1,
                    capacity=capacity,
                    zone="Основной зал",
                )


class TestBookingValidation(TestCase):
    """Проверяет правила валидации данных бронирования."""

    def test_validate_guests_accepts_positive_values(self) -> None:
        """Положительное количество гостей допустимо."""
        for guests in (1, 2, 6, 10):
            with self.subTest(guests=guests):
                result = Booking.validate_guests(guests)

                self.assertEqual(result, guests)

    def test_validate_guests_rejects_non_positive_values(self) -> None:
        """Нулевое и отрицательное количество гостей недопустимо."""
        for guests in (-10, -1, 0):
            with (
                self.subTest(guests=guests),
                self.assertRaises(ValidationError),
            ):
                Booking.validate_guests(guests)

    def test_validate_name_accepts_valid_values(self) -> None:
        """Допустимые имена очищаются от крайних пробелов."""
        cases = (
            ("А", "А"),
            ("Анна", "Анна"),
            ("  Анна  ", "Анна"),
            ("Анна-Мария", "Анна-Мария"),
            ("А" * 50, "А" * 50),
        )

        for raw, expected in cases:
            with self.subTest(raw=raw):
                result = Booking.validate_name(raw)

                self.assertEqual(result, expected)

    def test_validate_name_rejects_invalid_values(self) -> None:
        """Пустые, слишком длинные имена и имена без букв недопустимы."""
        for name in ("", "   ", "12345", "---", "А" * 51):
            with (
                self.subTest(name=name),
                self.assertRaises(ValidationError),
            ):
                Booking.validate_name(name)

    def test_validate_phone_accepts_valid_formats(self) -> None:
        """Корректные номера телефонов нормализуются."""
        cases = (
            ("+79991234567", "+79991234567"),
            ("89991234567", "89991234567"),
            ("+7 (999) 123-45-67", "+79991234567"),
            ("8 (999) 123-45-67", "89991234567"),
        )

        for raw, expected in cases:
            with self.subTest(raw=raw):
                result = Booking.validate_phone(raw)

                self.assertEqual(result, expected)

    def test_validate_phone_rejects_invalid_formats(self) -> None:
        """Некорректные номера телефонов вызывают исключение."""
        phones = (
            "",
            "12345",
            "+7999123456",
            "+799912345678",
            "+19991234567",
            "79991234567",
            "+7999ABC4567",
        )

        for phone in phones:
            with (
                self.subTest(phone=phone),
                self.assertRaises(ValidationError),
            ):
                Booking.validate_phone(phone)

    def test_booking_normalizes_customer_data(self) -> None:
        """При создании брони имя и телефон нормализуются."""
        booking = Booking(
            id=1,
            table_number=1,
            guests=2,
            start=datetime(2030, 5, 12, 19, 0),
            customer_name="  Анна  ",
            customer_phone="8 (999) 123-45-67",
        )

        self.assertEqual(booking.customer_name, "Анна")
        self.assertEqual(booking.customer_phone, "89991234567")

    def test_booking_rejects_invalid_customer_data(self) -> None:
        """Конструктор бронирования применяет правила валидации."""
        cases = (
            (0, "Анна", "+79991234567"),
            (2, "", "+79991234567"),
            (2, "Анна", "12345"),
        )

        for guests, name, phone in cases:
            with (
                self.subTest(guests=guests, name=name, phone=phone),
                self.assertRaises(ValidationError),
            ):
                Booking(
                    id=1,
                    table_number=1,
                    guests=guests,
                    start=datetime(2030, 5, 12, 19, 0),
                    customer_name=name,
                    customer_phone=phone,
                )


class TestBooking(TestCase):
    """Проверяет поведение объекта бронирования."""

    def setUp(self) -> None:
        """Создаёт новое бронирование перед каждым тестом."""
        self.start = datetime(2030, 5, 12, 19, 0)
        self.booking = Booking(
            id=1,
            table_number=1,
            guests=2,
            start=self.start,
            customer_name="Анна",
            customer_phone="+79991234567",
        )

    def test_booking_end_is_two_hours_after_start(self) -> None:
        """Продолжительность бронирования составляет два часа."""
        expected = self.start + timedelta(hours=2)

        result = self.booking.end

        self.assertEqual(result, expected)

    def test_booking_is_active_depends_on_status(self) -> None:
        """Активность брони определяется её статусом."""
        cases = (
            (BookingStatus.ACTIVE, True),
            (BookingStatus.CANCELLED, False),
        )

        for status, expected in cases:
            with self.subTest(status=status):
                self.booking.status = status

                result = self.booking.is_active()

                self.assertEqual(result, expected)

    def test_booking_overlaps_intervals(self) -> None:
        """Проверяет пересечение и касание границ интервалов."""
        cases = (
            (-180, -60, False),
            (-120, 0, False),
            (-60, 60, True),
            (0, 120, True),
            (30, 90, True),
            (-60, 180, True),
            (60, 180, True),
            (120, 240, False),
            (180, 300, False),
        )

        for start_offset, end_offset, expected in cases:
            with self.subTest(
                start_offset=start_offset,
                end_offset=end_offset,
            ):
                interval_start = self.start + timedelta(minutes=start_offset)
                interval_end = self.start + timedelta(minutes=end_offset)

                result = self.booking.overlaps(interval_start, interval_end)

                self.assertEqual(result, expected)


class TestRestaurant(TestCase):
    """Проверяет поведение модели ресторана."""

    def test_working_hours_returns_formatted_interval(self) -> None:
        """Время работы ресторана выводится в формате ЧЧ:ММ–ЧЧ:ММ."""
        restaurant = Restaurant(
            name="Маруся",
            address="Волгоград",
            opens_at=time(9, 0),
            closes_at=time(23, 0),
            phone="+79991234567",
        )

        result = restaurant.working_hours()

        self.assertEqual(result, "09:00–23:00")
