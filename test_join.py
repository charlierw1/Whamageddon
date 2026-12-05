import importlib
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

from discord.ext import commands


class JoinGuildTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.database = MagicMock()
        cls.previous_main = sys.modules.pop("main", None)
        previous_db = sys.modules.get("dbAccess")
        sys.modules["dbAccess"] = cls.database
        try:
            with patch.object(threading.Thread, "start"), patch.object(commands.Bot, "run"):
                cls.main = importlib.import_module("main")
        finally:
            if previous_db is None:
                del sys.modules["dbAccess"]
            else:
                sys.modules["dbAccess"] = previous_db

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop("main", None)
        if cls.previous_main is not None:
            sys.modules["main"] = cls.previous_main

    def setUp(self):
        self.database.reset_mock()
        self.database.checkGuild.return_value = True
        self.database.checkUser.return_value = True
        self.database.checkAttempt.return_value = False
        self.interaction = SimpleNamespace(
            guild=SimpleNamespace(id=123),
            user=SimpleNamespace(id=456),
            channel_id=789,
            response=SimpleNamespace(send_message=AsyncMock()),
        )
        self.game_patch = patch.object(self.main, "isGameActive", return_value=True)
        self.whitelist_patch = patch.object(self.main, "checkWhitelist", return_value=True)
        self.game_patch.start()
        self.whitelist = self.whitelist_patch.start()
        self.addCleanup(self.game_patch.stop)
        self.addCleanup(self.whitelist_patch.stop)

    async def join(self):
        await self.main.client.tree.get_command("join").callback(self.interaction)

    async def test_new_user_is_linked_to_guild(self):
        self.database.checkUser.return_value = False

        await self.join()

        self.database.insertUser.assert_called_once_with(456)
        self.database.insertGuildUsers.assert_called_once_with(123, [456])
        self.database.insertAttempt.assert_called_once_with(self.main.currentYear, 456)
        self.assertEqual(
            [c for c in self.database.mock_calls if c[0] in ("insertUser", "insertGuildUsers")],
            [call.insertUser(456), call.insertGuildUsers(123, [456])],
        )

    async def test_existing_attempt_is_still_linked_to_guild(self):
        self.database.checkAttempt.return_value = True

        await self.join()

        self.database.insertGuildUsers.assert_called_once_with(123, [456])
        self.database.insertAttempt.assert_not_called()

    async def test_non_whitelisted_channel_does_not_link_user(self):
        self.whitelist.return_value = False

        await self.join()

        self.database.insertGuildUsers.assert_not_called()


if __name__ == "__main__":
    unittest.main()
