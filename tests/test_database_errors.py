import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import mysql.connector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import server
import db_config


class DatabaseErrorResponseTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()

    def test_1045_response_is_actionable_without_exposing_password(self):
        secret_marker = "do-not-log-this-password"
        error = mysql.connector.Error(msg=f"Access denied using {secret_marker}", errno=1045)
        with patch.object(server.mysql.connector, "connect", side_effect=error), \
             patch.object(db_config, "get_database_settings") as db_settings, \
             patch.object(server, "get_database_settings") as settings, \
             self.assertLogs("server", level="ERROR") as logs:
            db_settings.return_value.host = "127.0.0.1"
            db_settings.return_value.port = 3306
            db_settings.return_value.user = "app_user"
            db_settings.return_value.password = secret_marker
            db_settings.return_value.database = "vehicle_workshop"
            db_settings.return_value.safe_description.return_value = (
                "host='127.0.0.1' port=3306 user='app_user' database='vehicle_workshop'"
            )
            settings.return_value.safe_description.return_value = (
                "host='127.0.0.1' port=3306 user='app_user' database='vehicle_workshop'"
            )
            response = self.client.post("/api/login", json={"username": "someone", "password": "irrelevant"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("1045", response.json["error"])
        self.assertNotIn(secret_marker, response.get_data(as_text=True))
        self.assertNotIn(secret_marker, "\n".join(logs.output))
        self.assertIn("host=", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
