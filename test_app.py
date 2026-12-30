import tempfile
import unittest
from pathlib import Path

from app import create_app


class ReturnsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.token = "a" * 40
        self.client = create_app(self.path, self.token).test_client()
        self.headers = {"Authorization": "Bearer " + self.token}
        self.data = {
            "item": "Scarf",
            "shop": "Local",
            "method": "Mail",
            "cents": 1450,
            "deadline": "2027-01-01",
        }

    def test_security(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/api/returns").status_code, 401)
        self.assertEqual(
            self.client.get("/api/returns", base_url="http://evil.invalid").status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/returns", headers=self.headers, json={"item": "z" * 9000}
            ).status_code,
            413,
        )

    def test_validation(self):
        for bad in [
            {"cents": True},
            {"item": " "},
            {"deadline": "2026-02-29"},
            {"received": 30},
            {"method": "Air"},
            {"sent": "2026-01-01", "received": 1451},
        ]:
            self.assertEqual(
                self.client.post(
                    "/api/returns", json=self.data | bad, headers=self.headers
                ).status_code,
                400,
            )

    def test_lifecycle(self):
        url = "/api/returns"
        row = self.client.post(url, json=self.data, headers=self.headers).json["rows"][
            0
        ]
        self.assertEqual(row["shop"], "Local")
        record = url + "/" + str(row["id"])
        row["sent"] = "2026-12-30"
        self.assertEqual(
            self.client.put(record, json=row, headers=self.headers).json["pending"],
            1450,
        )
        row["received"] = 1400
        self.client.put(record, json=row, headers=self.headers)
        new_client = create_app(self.path, self.token).test_client()
        totals = new_client.get(url, headers=self.headers).json
        self.assertEqual(
            (totals["pending"], totals["refunded"], totals["difference"]), (0, 1400, 50)
        )
        self.assertEqual(
            new_client.delete(record, headers=self.headers).json["rows"], []
        )

    def test_sample_guard(self):
        self.assertEqual(
            len(
                self.client.post("/api/sample", json={}, headers=self.headers).json[
                    "rows"
                ]
            ),
            5,
        )
        self.assertEqual(
            self.client.post("/api/sample", json={}, headers=self.headers).status_code,
            409,
        )
