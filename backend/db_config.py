"""Single, secret-safe MySQL configuration for every backend route."""

import os
from dataclasses import dataclass
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"

# The project-local file is authoritative when present. This prevents a stale
# inherited Windows environment value from silently overriding a changed .env.
# Deployments without a .env can continue to provide settings through the process
# environment.
load_dotenv(ENV_FILE, override=True)


class DatabaseConfigurationError(ValueError):
    """A required database setting is missing or malformed (never includes values)."""


@dataclass(frozen=True)
class DatabaseSettings:
    host: str
    port: int
    user: str
    password: str
    database: str

    def safe_description(self):
        return f"host={self.host!r} port={self.port} user={self.user!r} database={self.database!r}"


def get_database_settings(environ=None):
    env = os.environ if environ is None else environ
    required = ("WORKSHOP_DB_USER", "WORKSHOP_DB_PASSWORD", "WORKSHOP_DB_NAME")
    missing = [key for key in required if key not in env]
    if missing:
        names = ", ".join(missing)
        raise DatabaseConfigurationError(
            f"Missing required MySQL setting(s): {names}. Set them in the project-root .env. "
            "WORKSHOP_DB_PASSWORD may be explicitly empty only when the MySQL account has no password."
        )

    host = (env.get("WORKSHOP_DB_HOST") or "127.0.0.1").strip()
    user = env["WORKSHOP_DB_USER"].strip()
    database = env["WORKSHOP_DB_NAME"].strip()
    if not host or not user or not database:
        raise DatabaseConfigurationError(
            "WORKSHOP_DB_HOST, WORKSHOP_DB_USER, and WORKSHOP_DB_NAME must not be blank."
        )
    try:
        port = int(env.get("WORKSHOP_DB_PORT", "3306"))
    except (TypeError, ValueError) as error:
        raise DatabaseConfigurationError("WORKSHOP_DB_PORT must be an integer.") from error
    if not 1 <= port <= 65535:
        raise DatabaseConfigurationError("WORKSHOP_DB_PORT must be between 1 and 65535.")

    return DatabaseSettings(
        host=host,
        port=port,
        user=user,
        password=env["WORKSHOP_DB_PASSWORD"],
        database=database,
    )


def connect_database():
    settings = get_database_settings()
    return mysql.connector.connect(
        host=settings.host,
        port=settings.port,
        user=settings.user,
        password=settings.password,
        database=settings.database,
        connection_timeout=5,
        use_pure=True,
    )
