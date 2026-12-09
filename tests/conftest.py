"""Keep API tests confined to the disposable PostgreSQL test database."""
import os
from urllib.parse import urlsplit

import pytest

database_url = os.getenv("CARELINK_DATABASE_URL", "")
if urlsplit(database_url).path.rstrip("/") != "/carelink_test":
    raise RuntimeError("Tests require CARELINK_DATABASE_URL to point to carelink_test")

from app import main


@pytest.fixture(autouse=True)
def clear_test_records():
    main.migrate()
    with main.db() as connection:
        connection.execute("TRUNCATE TABLE contact_attempt, visit, patient RESTART IDENTITY CASCADE")
    yield
