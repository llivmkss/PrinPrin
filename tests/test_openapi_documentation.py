"""Тесты полноты документации OpenAPI."""

from unittest import TestCase

from fastapi.testclient import TestClient

from marusya.api.main import create_app

EXPECTED_RESPONSES = {
    ("/api/v1/restaurant", "get"): {"200"},
    ("/api/v1/tables/available", "get"): {"200", "400", "422"},
    ("/api/v1/bookings", "post"): {"201", "400", "409", "422"},
    ("/api/v1/bookings/{booking_id}", "get"): {"200", "404", "422"},
    ("/api/v1/bookings/{booking_id}/cancel", "post"): {
        "200",
        "404",
        "409",
        "422",
    },
    ("/api/v1/admin/bookings", "get"): {"200", "401"},
    ("/api/v1/admin/bookings/{booking_id}", "get"): {
        "200",
        "401",
        "404",
        "422",
    },
    ("/api/v1/admin/occupancy", "get"): {"200", "400", "401", "422"},
}


class TestOpenApiDocumentation(TestCase):
    """Проверяет полноту и согласованность документации API."""

    def setUp(self) -> None:
        """Получает спецификацию из тестового приложения."""
        app = create_app(demo_mode=True)
        client = TestClient(app)

        self.addCleanup(client.close)

        response = client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)

        self.schema = response.json()

    def test_all_operations_have_documentation(self) -> None:
        """Все операции имеют название, описание и пример успеха."""
        for path, method in EXPECTED_RESPONSES:
            with self.subTest(path=path, method=method):
                operation = self.schema["paths"][path][method]

                self.assertTrue(operation["summary"].strip())
                self.assertTrue(operation["description"].strip())

                responses = operation["responses"]
                success_code = "201" if "201" in responses else "200"
                success = responses[success_code]

                self.assertTrue(success["description"].strip())

                content = success["content"]["application/json"]

                self.assertIn("schema", content)
                self.assertIn("example", content)

    def test_expected_responses_use_correct_schemas(self) -> None:
        """Все ожидаемые ошибки используют единую схему ErrorResponse."""
        for (path, method), expected in EXPECTED_RESPONSES.items():
            responses = self.schema["paths"][path][method]["responses"]

            with self.subTest(path=path, method=method):
                self.assertEqual(set(responses), expected)

            for code in expected:
                if int(code) >= 400:
                    with self.subTest(path=path, code=code):
                        response = responses[code]
                        content = response["content"]["application/json"]

                        self.assertTrue(response["description"].strip())
                        self.assertEqual(
                            content["schema"]["$ref"],
                            "#/components/schemas/ErrorResponse",
                        )
                        self.assertIsInstance(
                            content["example"]["detail"],
                            str,
                        )

        properties = self.schema["components"]["schemas"]["ErrorResponse"]["properties"]

        self.assertEqual(properties["detail"]["type"], "string")

    def test_admin_operations_document_http_basic(self) -> None:
        """Административные операции документируют HTTP Basic."""
        security = self.schema["components"]["securitySchemes"]["HTTPBasic"]

        self.assertEqual(security["type"], "http")
        self.assertEqual(security["scheme"], "basic")

        for path, method in EXPECTED_RESPONSES:
            operation = self.schema["paths"][path][method]

            with self.subTest(path=path, method=method):
                if path.startswith("/api/v1/admin/"):
                    self.assertIn(
                        {"HTTPBasic": []},
                        operation["security"],
                    )
                    self.assertIn(
                        "WWW-Authenticate",
                        operation["responses"]["401"]["headers"],
                    )
                else:
                    self.assertFalse(operation.get("security"))
