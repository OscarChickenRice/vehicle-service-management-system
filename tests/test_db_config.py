import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from db_config import DatabaseConfigurationError, connect_database, get_database_settings


class DatabaseConfigurationTests(unittest.TestCase):
    def test_explicit_empty_password_is_supported(self):
        settings = get_database_settings({
            "WORKSHOP_DB_USER": "local_user",
            "WORKSHOP_DB_PASSWORD": "",
            "WORKSHOP_DB_NAME": "vehicle_workshop",
        })
        self.assertEqual(settings.host, "127.0.0.1")
        self.assertEqual(settings.port, 3306)
        self.assertEqual(settings.password, "")

    def test_missing_password_is_not_silently_treated_as_empty(self):
        with self.assertRaisesRegex(DatabaseConfigurationError, "WORKSHOP_DB_PASSWORD"):
            get_database_settings({
                "WORKSHOP_DB_USER": "local_user",
                "WORKSHOP_DB_NAME": "vehicle_workshop",
            })

    def test_invalid_port_has_safe_diagnostic(self):
        with self.assertRaisesRegex(DatabaseConfigurationError, "must be an integer"):
            get_database_settings({
                "WORKSHOP_DB_USER": "local_user",
                "WORKSHOP_DB_PASSWORD": "secret-not-in-error",
                "WORKSHOP_DB_NAME": "vehicle_workshop",
                "WORKSHOP_DB_PORT": "not-a-port",
            })

    def test_connect_uses_configured_values_and_preserves_blank_password(self):
        env = {
            "WORKSHOP_DB_HOST": "localhost",
            "WORKSHOP_DB_PORT": "3307",
            "WORKSHOP_DB_USER": "local_user",
            "WORKSHOP_DB_PASSWORD": "",
            "WORKSHOP_DB_NAME": "vehicle_workshop",
        }
        with patch.dict("os.environ", env, clear=True), patch("db_config.mysql.connector.connect") as connect:
            connect_database()
        connect.assert_called_once_with(
            host="localhost", port=3307, user="local_user", password="",
            database="vehicle_workshop", connection_timeout=5, use_pure=True,
        )


if __name__ == "__main__":
    unittest.main()
