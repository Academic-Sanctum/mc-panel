"""Exercise the QQ # command without a real game server, OneBot or avatar downloads."""
import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image

from app import bridge, onebot, player_list, rcon
from app.mcdr import MCDRManager
from app.models import Server


class PlayerListTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name in ("_ONLINE", "_JOIN_TS", "_BOTS", "_PENDING_LEAVES", "_PRESENCE_VERSION"):
            self.enterContext(patch.object(bridge, name, {}))
        self.manager = MCDRManager()
        self.manager.line_hook = bridge.handle_line
        self.manager.is_running = Mock(return_value=True)
        self.manager.send_raw = AsyncMock()
        self.enterContext(patch.object(player_list, "manager", self.manager))
        self.query = self.enterContext(patch.object(rcon, "query", new_callable=AsyncMock))
        self.server = Server(id=1, name="Survival", group_id=1, server_type="fabric",
                             rcon_enabled=True, rcon_port=25575, rcon_password="test")
        self.db = self.enterContext(patch.object(onebot, "SessionLocal")).return_value
        self.db.scalars.return_value.all.return_value = [self.server]
        self.db.get.return_value.name = "Example"
        self.render = self.enterContext(patch("app.qqimg.player_list_image.render_player_list_image",
                                             return_value=Image.new("RGB", (1, 1))))
        self.send = self.enterContext(patch.object(onebot.client, "send_group"))
        self.enterContext(patch("app.players.read_players", return_value=[]))
        self.broadcast = self.enterContext(patch.object(bridge, "_broadcast"))
        self.enterContext(patch.object(bridge, "_presence_scope", return_value=(("server", 1), [1])))
        self.enterContext(patch.object(bridge, "_group_online_count", return_value=0))

    def tearDown(self):
        for pending in bridge._PENDING_LEAVES.values():
            pending["timer"].cancel()
        self.assertFalse(self.manager._subscribers.get(1))

    async def test_image_replaces_seven_stale_players_with_one_real_player(self):
        online = {"CalciumSilicate", *(f"Offline{i}" for i in range(6))}
        bridge._ONLINE[1] = online
        bridge._JOIN_TS.update({(1, name): 1234.0 for name in online})
        self.query.return_value = "There are 1 of a max of 20 players online: CalciumSilicate"
        await onebot._cmd_show_players(123, [1])
        self.query.assert_awaited_once_with("127.0.0.1", 25575, "test", "list")
        self.manager.send_raw.assert_not_awaited()
        self.render.assert_called_once_with("Example", [{"name": "Survival", "players": [
            {"name": "CalciumSilicate", "uuid": None, "login_time": 1234.0}
        ]}])
        self.assertEqual(bridge.online_players(1), {"CalciumSilicate"})
        self.assertEqual(bridge._JOIN_TS, {(1, "CalciumSilicate"): 1234.0})
        self.broadcast.assert_not_called()
        self.send.assert_called_once()

    async def test_console_fallback_ignores_history_chat_and_truncated_lists(self):
        self.query.side_effect = rcon.RconError("unavailable")
        self.manager._append_line(1, "[Server thread/INFO]: There are 0 of a max of 20 players online:")
        bridge._BOTS[1] = {"Bot"}

        async def reply(sid, command):
            for line in ("<Bob> There are 0 of a max of 20 players online:",
                         "There are 3 of a max of 20 players online: Alice",
                         "There are 2 of a max of 20 players online: Alice, Alice",
                         "There are 2 of a max of 20 players online: §aAlice§r, Bot"):
                self.manager._append_line(sid, f"\033[32m[Server]\033[0m [02:16:00] [Server thread/INFO]: {line}")

        self.manager.send_raw.side_effect = reply
        await onebot._cmd_show_players(123, [1])
        self.manager.send_raw.assert_awaited_once_with(1, "list")
        self.assertEqual(bridge.online_players(1), {"Alice"})
        self.assertIsNone(bridge.online_since(1, "Alice"))

    async def test_system_chat_console_without_rcon(self):
        self.server.rcon_enabled = False
        bridge._ONLINE[1] = {"CalciumSilicate", "Offline"}
        prefix = "[Server] [03:06:54] [Server thread/INFO]: "

        async def reply(sid, command):
            self.manager._append_line(sid, prefix + "<Eve> System chat: There are 0 of a max of 20 players online:")
            self.manager._append_line(sid, prefix + "System chat: There are 1 of a max of 20 players online: CalciumSilicate")

        self.manager.send_raw.side_effect = reply
        await onebot._cmd_show_players(123, [1])
        self.assertEqual(bridge.online_players(1), {"CalciumSilicate"})
        self.query.assert_not_awaited()

    async def test_zero_is_authoritative_and_stopped_server_is_not_queried(self):
        stopped = Server(id=2, name="Stopped", server_type="vanilla")
        self.db.scalars.return_value.all.return_value = [self.server, stopped]
        self.manager.is_running.side_effect = lambda sid: sid == 1
        bridge._ONLINE.update({1: {"Old"}, 2: {"Stale"}})
        self.query.return_value = "There are 0 of a max of 20 players online: "
        await onebot._cmd_show_players(123, [1, 2])
        self.render.assert_called_once_with("Example", [])
        self.assertFalse(bridge.online_players(1))
        self.assertFalse(bridge.online_players(2))
        self.query.assert_awaited_once()
        self.manager.send_raw.assert_not_awaited()

    async def test_no_reply_is_not_an_empty_list_or_a_cached_count(self):
        self.server.rcon_enabled = False
        bridge._ONLINE[1] = {"Stale"}
        with patch.object(player_list, "_CONSOLE_TIMEOUT", 0.02):
            await onebot._cmd_show_players(123, [1])
        self.render.assert_called_once_with("Example", [{"name": "Survival", "players": [], "unavailable": True}])
        self.assertEqual(bridge.online_players(1), {"Stale"})
        self.query.assert_not_awaited()

    async def test_one_failed_server_does_not_hide_healthy_server(self):
        other = Server(id=2, name="Other", server_type="forge")
        self.db.scalars.return_value.all.return_value = [self.server, other]
        self.query.return_value = "当前有 1 名玩家在线，最多可容纳 20 名玩家：§aAlex§r"
        self.manager.send_raw.side_effect = RuntimeError("offline")
        bridge._ONLINE[2] = {"Stale"}
        await onebot._cmd_show_players(123, [1, 2])
        self.render.assert_called_once_with("Example", [
            {"name": "Survival", "players": [{"name": "Alex", "uuid": None, "login_time": None}]},
            {"name": "Other", "players": [], "unavailable": True},
        ])

    async def test_parallel_requests_share_query_and_retry_racing_disconnect(self):
        bridge._ONLINE[1] = {"Alex"}

        async def response(*args):
            if self.query.await_count == 1:
                bridge.handle_line(1, "[Server thread/INFO]: Alex lost connection: Disconnected")
                return "There are 1 of a max of 20 players online: Alex"
            return "There are 0 of a max of 20 players online:"

        self.query.side_effect = response
        results = await asyncio.gather(player_list.refresh(self.server), player_list.refresh(self.server))
        self.assertEqual(results, [True, True])
        self.assertEqual(self.query.await_count, 2)
        self.assertFalse(bridge.online_players(1))
