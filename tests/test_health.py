from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from backend.main import create_app


class HealthTest(unittest.TestCase):
    def test_ready_after_sqlite_startup(self):
        with TemporaryDirectory() as directory:
            database = Path(directory) / "data" / "citycare.sqlite3"
            with TestClient(create_app(database)) as client:
                response = client.get("/api/health")

            self.assertTrue(database.is_file())
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ready", "database": "ready"})
