import importlib
import os
import unittest
from unittest.mock import MagicMock, patch

import mariadb


with patch.dict(os.environ, {"DB_PORT": "3306"}), patch.object(
    mariadb, "ConnectionPool"
):
    db = importlib.import_module("dbAccess")


class DatabasePoolTests(unittest.TestCase):
    def setUp(self):
        self.pool = MagicMock()
        self.pool.pool_size = 5
        self.pool.connection_count = 5
        self.connection = MagicMock()
        self.cursor = MagicMock()
        self.cursor.connection = self.connection
        self.connection.cursor.return_value.__enter__.return_value = self.cursor
        self.pool.get_connection.return_value = self.connection
        self.pool_patch = patch.object(db, "pool", self.pool)
        self.pool_patch.start()
        self.addCleanup(self.pool_patch.stop)

    def test_read_returns_connection_to_pool(self):
        self.cursor.fetchone.return_value = (1,)

        self.assertTrue(db.getToggle(123))

        self.cursor.execute.assert_called_once_with(
            "SELECT WhitelistEnabled FROM guilds WHERE GuildID=?", (123,)
        )
        self.connection.close.assert_called_once()
        self.connection.commit.assert_not_called()

    def test_write_commits_on_checked_out_connection(self):
        db.insertGuild(123)

        self.connection.commit.assert_called_once()
        self.connection.close.assert_called_once()

    def test_failed_query_returns_connection_without_commit(self):
        self.cursor.execute.side_effect = mariadb.InterfaceError("disconnected")

        with self.assertRaises(db.DatabaseUnavailableError):
            db.insertGuild(123)

        self.connection.commit.assert_not_called()
        self.connection.close.assert_called_once()

    def test_replenishes_pool_after_failed_replacement(self):
        self.pool.connection_count = 0
        self.pool.get_connection.side_effect = [
            mariadb.PoolError("No connection available"),
            self.connection,
        ]
        self.cursor.fetchone.return_value = (1,)

        self.assertTrue(db.getToggle(123))

        self.pool.add_connection.assert_called_once()
        self.connection.close.assert_called_once()

    def test_full_pool_reports_unavailable(self):
        self.pool.get_connection.side_effect = mariadb.PoolError("No connection available")

        with self.assertRaises(db.DatabaseUnavailableError):
            db.getToggle(123)

        self.pool.add_connection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
