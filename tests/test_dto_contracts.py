"""Тесты ограничений, валидаторов и документации DTO."""

from unittest import TestCase

from pydantic import ValidationError

from marusya.dtos.requests import AdminLoginRequest
from marusya.dtos.requests import AvailableTablesRequest
from marusya.dtos.requests import CreateBookingRequest
from marusya.dtos.requests import OccupancySearchRequest
from marusya.dtos.responses import BookingResponse
from marusya.dtos.responses import RestaurantResponse
from marusya.dtos.responses import TableOccupancyResponse
from marusya.dtos.responses import TableResponse


class TestDTOContracts(TestCase):
    """Проверяет согласованность DTO и их JSON-схем."""

    def setUp(self) -> None:
        """Подготавливает корректные данные бронирования."""
        self.booking_data = {
            "id": 1,
            "table_number": 3,
            "guests": 2,
            "start": "2030-05-12T19:00:00",
            "end": "2030-05-12T21:00:00",
            "customer_name": "Анна",
            "customer_phone": "+79991234567",
            "status": "активно",
        }

    def test_booking_accepts_valid_interval(self) -> None:
        """Окончание бронирования позже начала допустимо."""
        response = BookingResponse.model_validate(self.booking_data)

        self.assertGreater(response.end, response.start)

    def test_booking_rejects_invalid_interval(self) -> None:
        """Окончание раньше начала или одновременно с ним недопустимо."""
        cases = (
            "2030-05-12T18:59:59",
            "2030-05-12T19:00:00",
        )

        for end in cases:
            with (
                self.subTest(end=end),
                self.assertRaisesRegex(
                    ValidationError,
                    "Время окончания должно быть позже времени начала",
                ),
            ):
                BookingResponse.model_validate({**self.booking_data, "end": end})

    def test_booking_rejects_timezone_aware_datetime(self) -> None:
        """Ответ бронирования использует время без часового пояса."""
        cases = (
            ("start", "2030-05-12T19:00:00Z"),
            ("end", "2030-05-12T21:00:00+03:00"),
        )

        for field, value in cases:
            with (
                self.subTest(field=field),
                self.assertRaises(ValidationError),
            ):
                BookingResponse.model_validate({**self.booking_data, field: value})

    def test_booking_rejects_non_positive_numeric_fields(self) -> None:
        """Идентификаторы и количество гостей положительные."""
        for field in ("id", "table_number", "guests"):
            for value in (-1, 0):
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValidationError),
                ):
                    BookingResponse.model_validate({**self.booking_data, field: value})

    def test_all_dto_fields_have_descriptions_and_examples(self) -> None:
        """Все поля DTO имеют описания и примеры для документации."""
        models = (
            AvailableTablesRequest,
            CreateBookingRequest,
            AdminLoginRequest,
            OccupancySearchRequest,
            RestaurantResponse,
            TableResponse,
            BookingResponse,
            TableOccupancyResponse,
        )

        for model in models:
            properties = model.model_json_schema()["properties"]

            for name, field in properties.items():
                with self.subTest(model=model.__name__, field=name):
                    self.assertTrue(field.get("description"))
                    self.assertTrue(field.get("examples"))

    def test_booking_schema_contains_field_constraints(self) -> None:
        """Ограничения полей присутствуют в JSON-схеме."""
        properties = BookingResponse.model_json_schema()["properties"]

        for field in ("id", "table_number", "guests"):
            with self.subTest(field=field):
                self.assertEqual(
                    properties[field]["exclusiveMinimum"],
                    0,
                )

        self.assertEqual(
            properties["customer_name"]["minLength"],
            1,
        )
        self.assertEqual(
            properties["customer_name"]["maxLength"],
            50,
        )
        self.assertEqual(
            properties["customer_phone"]["minLength"],
            11,
        )
        self.assertEqual(
            properties["customer_phone"]["maxLength"],
            12,
        )

    def test_occupancy_examples_match_dto_contract(self) -> None:
        """Примеры вложенных объектов проходят валидацию."""
        properties = TableOccupancyResponse.model_json_schema()["properties"]
        table = properties["table"]["examples"][0]

        for bookings in properties["bookings"]["examples"]:
            with self.subTest(bookings=bookings):
                response = TableOccupancyResponse.model_validate(
                    {
                        "table": table,
                        "bookings": bookings,
                    }
                )

                self.assertEqual(response.table.number, 3)
                self.assertEqual(
                    len(response.bookings),
                    len(bookings),
                )
