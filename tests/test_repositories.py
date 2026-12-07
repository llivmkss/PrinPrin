"""Тесты InMemory- и SQLAlchemy-репозиториев."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from marusya.database import models as db
from marusya.database.repositories import SqlAdminRepository
from marusya.database.repositories import SqlBookingRepository
from marusya.database.repositories import SqlTableRepository
from marusya.models import Admin
from marusya.models import Booking
from marusya.models import BookingStatus
from marusya.models import Table
from marusya.repositories import InMemoryAdminRepository
from marusya.repositories import InMemoryBookingRepository
from marusya.repositories import InMemoryTableRepository

ROOT = Path(__file__).resolve().parents[1]

START = datetime(2030, 5, 12, 19, 0)


def make_booking(
    booking_id: int,
    table_number: int = 1,
    status: BookingStatus = BookingStatus.ACTIVE,
) -> Booking:
    """Создаёт бронирование для тестов репозиториев."""
    return Booking(
        id=booking_id,
        table_number=table_number,
        guests=2,
        start=START,
        customer_name="Анна",
        customer_phone="+79991234567",
        status=status,
    )


class TestInMemoryRepositories(TestCase):
    """Проверяет хранилища данных в оперативной памяти."""

    def setUp(self) -> None:
        """Создаёт независимые репозитории перед каждым тестом."""
        self.first_table = Table(
            number=1,
            capacity=2,
            zone="Основной зал",
        )
        self.second_table = Table(
            number=2,
            capacity=4,
            zone="У окна",
        )
        self.tables = InMemoryTableRepository([self.second_table, self.first_table])
        self.bookings = InMemoryBookingRepository()
        self.admin = Admin(
            login="admin",
            password_hash="test-hash",
        )
        self.admins = InMemoryAdminRepository([self.admin])

    def test_tables_are_sorted_by_number(self) -> None:
        """Столики возвращаются в порядке возрастания номера."""
        result = self.tables.list_all()

        self.assertEqual(
            result,
            [self.first_table, self.second_table],
        )

    def test_get_table_by_number(self) -> None:
        """Возвращается нужный столик или None."""
        cases = (
            (1, self.first_table),
            (2, self.second_table),
            (999, None),
        )

        for number, expected in cases:
            with self.subTest(number=number):
                result = self.tables.get(number)

                self.assertEqual(result, expected)

    def test_empty_booking_repository(self) -> None:
        """Пустое хранилище не содержит бронирований."""
        self.assertEqual(self.bookings.list_all(), [])
        self.assertEqual(self.bookings.list_by_table(1), [])
        self.assertIsNone(self.bookings.get(1))

    def test_booking_ids_are_unique(self) -> None:
        """Каждый новый идентификатор отличается от предыдущих."""
        result = [self.bookings.next_id() for _ in range(3)]

        self.assertEqual(result, [1, 2, 3])

    def test_add_and_get_booking(self) -> None:
        """Добавленное бронирование доступно по идентификатору."""
        booking = make_booking(self.bookings.next_id())

        self.bookings.add(booking)

        self.assertEqual(
            self.bookings.get(booking.id),
            booking,
        )
        self.assertEqual(self.bookings.list_all(), [booking])

    def test_update_booking_replaces_saved_record(self) -> None:
        """Обновление заменяет запись, не создавая дубликат."""
        original = make_booking(1)
        self.bookings.add(original)

        cancelled = replace(
            original,
            status=BookingStatus.CANCELLED,
        )
        self.bookings.update(cancelled)

        self.assertEqual(self.bookings.get(1), cancelled)
        self.assertEqual(self.bookings.list_all(), [cancelled])
        self.assertIs(original.status, BookingStatus.ACTIVE)

    def test_list_bookings_by_table(self) -> None:
        """Фильтрация учитывает номер столика и сохраняет отменённые брони."""
        first = make_booking(1, table_number=1)
        second = make_booking(2, table_number=2)
        cancelled = make_booking(
            3,
            table_number=1,
            status=BookingStatus.CANCELLED,
        )

        for booking in (first, second, cancelled):
            self.bookings.add(booking)

        cases = (
            (1, [first, cancelled]),
            (2, [second]),
            (999, []),
        )

        for number, expected in cases:
            with self.subTest(number=number):
                result = self.bookings.list_by_table(number)

                self.assertEqual(result, expected)

    def test_get_admin_by_login(self) -> None:
        """Поиск администратора выполняется по точному логину."""
        cases = (
            ("admin", self.admin),
            ("unknown", None),
            ("", None),
        )

        for login, expected in cases:
            with self.subTest(login=login):
                result = self.admins.get_by_login(login)

                self.assertEqual(result, expected)


class TestSqlRepositories(TestCase):
    """Проверяет SQL-репозитории на временной SQLite."""

    def setUp(self) -> None:
        """Создаёт чистую базу данных и сессию для каждого теста."""
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)

        with self.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")

        with self.engine.begin() as connection:
            config = Config(str(ROOT / "alembic.ini"))
            config.set_main_option("script_location", str(ROOT / "migrations"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

        self.session = Session(self.engine)
        self.addCleanup(self.session.close)

        self.first_table = Table(
            number=1,
            capacity=2,
            zone="Основной зал",
        )
        self.second_table = Table(
            number=2,
            capacity=4,
            zone="У окна",
            is_available=False,
        )

        self.session.add_all(
            [
                db.DiningTable(
                    number=2,
                    capacity=4,
                    zone="У окна",
                    is_available=False,
                ),
                db.DiningTable(
                    number=1,
                    capacity=2,
                    zone="Основной зал",
                    is_available=True,
                ),
                db.Admin(
                    login="admin",
                    password_hash="test-hash",
                ),
            ]
        )
        self.session.commit()

        self.tables = SqlTableRepository(self.session)
        self.bookings = SqlBookingRepository(self.session)
        self.admins = SqlAdminRepository(self.session)

    def test_tables_are_sorted_and_mapped(self) -> None:
        """Строки БД преобразуются в модели Table и сортируются."""
        result = self.tables.list_all()

        self.assertEqual(
            result,
            [self.first_table, self.second_table],
        )

    def test_get_table_by_number(self) -> None:
        """SQL-репозиторий возвращает столик или None."""
        cases = (
            (1, self.first_table),
            (2, self.second_table),
            (999, None),
        )

        for number, expected in cases:
            with self.subTest(number=number):
                result = self.tables.get(number)

                self.assertEqual(result, expected)

    def test_empty_booking_repository(self) -> None:
        """Пустая таблица бронирований возвращает пустые результаты."""
        self.assertEqual(self.bookings.list_all(), [])
        self.assertEqual(self.bookings.list_by_table(1), [])
        self.assertIsNone(self.bookings.get(999))

    def test_add_and_get_booking(self) -> None:
        """Бронирование сохраняется и считывается из базы данных."""
        booking = make_booking(1)

        self.bookings.add(booking)
        self.session.commit()

        result = self.bookings.get(1)

        self.assertEqual(result, booking)

    def test_update_booking_status(self) -> None:
        """Изменённый статус сохраняется без создания новой записи."""
        original = make_booking(1)
        self.bookings.add(original)
        self.session.commit()

        cancelled = replace(
            original,
            status=BookingStatus.CANCELLED,
        )
        self.bookings.update(cancelled)
        self.session.commit()

        self.assertEqual(self.bookings.get(1), cancelled)
        self.assertEqual(self.bookings.list_all(), [cancelled])

    def test_update_missing_booking_raises(self) -> None:
        """Обновление отсутствующей записи вызывает исключение."""
        booking = make_booking(999)

        with self.assertRaises(LookupError):
            self.bookings.update(booking)

        self.assertEqual(self.bookings.list_all(), [])

    def test_list_bookings_by_table_and_id(self) -> None:
        """Бронирования фильтруются по столику и сортируются по id."""
        first = make_booking(1, table_number=1)
        second = make_booking(2, table_number=2)
        cancelled = make_booking(
            3,
            table_number=1,
            status=BookingStatus.CANCELLED,
        )

        for booking in (cancelled, second, first):
            self.bookings.add(booking)

        self.session.commit()

        self.assertEqual(
            self.bookings.list_all(),
            [first, second, cancelled],
        )

        cases = (
            (1, [first, cancelled]),
            (2, [second]),
            (999, []),
        )

        for number, expected in cases:
            with self.subTest(number=number):
                result = self.bookings.list_by_table(number)

                self.assertEqual(result, expected)

    def test_get_admin_by_login(self) -> None:
        """Данные администратора корректно преобразуются из БД."""
        admin = Admin(
            login="admin",
            password_hash="test-hash",
        )
        cases = (
            ("admin", admin),
            ("unknown", None),
            ("", None),
        )

        for login, expected in cases:
            with self.subTest(login=login):
                result = self.admins.get_by_login(login)

                self.assertEqual(result, expected)

    def test_booking_rejects_missing_table(self) -> None:
        """Внешний ключ запрещает бронь несуществующего столика."""
        booking = make_booking(
            booking_id=1,
            table_number=999,
        )

        with self.assertRaises(IntegrityError):
            self.bookings.add(booking)

        self.session.rollback()
        self.assertEqual(self.bookings.list_all(), [])

    def test_table_with_booking_cannot_be_deleted(self) -> None:
        """Внешний ключ запрещает удаление столика с бронированием."""
        self.bookings.add(make_booking(1, table_number=1))
        self.session.commit()

        row = self.session.get(db.DiningTable, 1)
        self.session.delete(row)

        with self.assertRaises(IntegrityError):
            self.session.flush()

        self.session.rollback()
        self.assertIsNotNone(self.tables.get(1))

    def test_database_rejects_invalid_capacity(self) -> None:
        """Ограничение базы данных запрещает нулевую вместимость."""
        table = db.DiningTable(
            number=3,
            capacity=0,
            zone="Терраса",
            is_available=True,
        )
        self.session.add(table)

        with self.assertRaises(IntegrityError):
            self.session.flush()

        self.session.rollback()
        self.assertIsNone(self.tables.get(3))


class TestPostgreSqlSequence(TestCase):
    """Проверяет получение идентификатора без PostgreSQL."""

    def test_next_id_uses_database_sequence(self) -> None:
        """Репозиторий получает идентификатор через SQLAlchemy Session."""
        session = Mock(spec=Session)
        session.scalar.return_value = 42
        repository = SqlBookingRepository(session)

        result = repository.next_id()

        self.assertEqual(result, 42)
        session.scalar.assert_called_once()

        statement = session.scalar.call_args.args[0]
        self.assertIn("nextval", str(statement))
        self.assertIn(
            "pg_get_serial_sequence",
            str(statement),
        )
