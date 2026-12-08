"""Shared test helpers: every test gets its own empty database."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.database import memory


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        folder = Path(self._folder.name)
        self._patches = [
            patch.object(memory, "DATABASE_DIR", folder),
            patch.object(memory, "DATABASE_PATH", folder / "test.db"),
        ]
        for item in self._patches:
            item.start()
        memory.initialize_database()
        from app.automation import confirm
        confirm.clear()

    def tearDown(self):
        for item in self._patches:
            item.stop()
        self._folder.cleanup()

    def make_user(self, email="a@example.com"):
        from app.core.security import hash_password
        from app.database import records

        return records.create_user(email, "Test", hash_password("password123"))
