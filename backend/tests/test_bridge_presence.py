import asyncio
import unittest
from unittest.mock import patch

from app import bridge


class PresenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        bridge._ONLINE.clear()
        bridge._JOIN_TS.clear()
        bridge._BOTS.clear()
        bridge._PENDING_LEAVES.clear()
        self.broadcast = self.enterContext(patch.object(bridge, "_broadcast"))
        self.enterContext(patch.object(bridge, "TRANSFER_GRACE_SECONDS", 0.02))
        self.enterContext(patch.object(bridge, "_presence_scope", side_effect=lambda sid:
                                      (("proxy", 1), [1, 2]) if sid in (1, 2) else (("server", sid), [sid])))
        self.enterContext(patch.object(bridge, "_group_online_count", side_effect=lambda sid: len(
            {n for names in bridge._ONLINE.values() for n in names} |
            {p["name"] for p in bridge._PENDING_LEAVES.values()}
        )))

    def tearDown(self):
        for pending in bridge._PENDING_LEAVES.values():
            pending["timer"].cancel()
        bridge._PENDING_LEAVES.clear()

    def join(self, sid, name="Steve", address="/127.0.0.1"):
        bridge.handle_line(sid, f"[Server thread/INFO]: {name}[{address}] logged in with entity id 1")

    def leave(self, sid, name="Steve"):
        bridge.handle_line(sid, f"[Server thread/INFO]: {name} left the game")

    async def test_disconnect_without_leave_announcement_and_duplicate_leave(self):
        bridge.handle_line(1, "[Server] [02:16:22] [Server thread/INFO]: Alex[/[::1]:1234] logged in with entity id 1")
        self.assertEqual(bridge.online_players(1), {"Alex"})
        bridge.handle_line(1, "[Server thread/INFO]: <Bob> Alex lost connection: pretend")
        self.assertEqual(bridge.online_players(1), {"Alex"})
        self.broadcast.reset_mock()
        bridge.handle_line(1, "[Server thread/INFO] [minecraft/ServerGamePacketListenerImpl]: §ealex§r lost connection: Timed out")
        self.assertFalse(bridge.online_players(1))
        self.assertIsNone(bridge.online_since(1, "Alex"))
        self.leave(1, "Alex")
        await asyncio.sleep(0.04)
        self.broadcast.assert_called_once()
        self.assertEqual(self.broadcast.call_args.args[2], "-Alex (1→0)")

    async def test_system_chat_leave_alone_or_after_disconnect(self):
        prefix = "[Server] [02:16:03] [Server thread/INFO]: "
        for name in ("Alice", "Bob"):
            self.join(1, name)
        self.broadcast.reset_mock()
        bridge.handle_line(1, prefix + "Alice lost connection: Disconnected")
        bridge.handle_line(1, prefix + "System chat: Alice left the game")
        bridge.handle_line(1, prefix + "System chat: Bob left the game")
        self.assertFalse(bridge.online_players(1))
        await asyncio.sleep(0.04)
        self.assertEqual(self.broadcast.call_count, 2)

    async def test_lifecycle_markers_clear_presence_and_cancel_pending(self):
        for marker in ("[mc-panel] 进程已退出 (return code: 1)", "[mc-panel] 实例已启动"):
            self.join(1)
            self.join(1, "Alex")
            self.join(1, "Bot", "local")
            self.leave(1, "Alex")
            self.broadcast.reset_mock()
            bridge.handle_line(1, marker)
            await asyncio.sleep(0.04)
            self.broadcast.assert_not_called()
            self.assertFalse(bridge.online_players(1))
            self.assertFalse(bridge._PENDING_LEAVES)
            self.assertNotIn(1, bridge._BOTS)
            self.assertIsNone(bridge.online_since(1, "Steve"))

    async def test_snapshot_recovers_missed_proxy_join_without_announcements(self):
        self.join(1)
        since = bridge.online_since(1, "Steve")
        self.leave(1)
        bridge.reconcile_online(2, {"STEVE", "Alex"})
        await asyncio.sleep(0.04)
        self.assertEqual(bridge.online_since(2, "STEVE"), since)
        self.assertIsNone(bridge.online_since(2, "Alex"))
        self.broadcast.assert_called_once()

    async def test_transfer_and_real_exit(self):
        self.join(1)
        joined = bridge.online_since(1, "Steve")
        self.leave(1)
        self.join(2)
        await asyncio.sleep(0.04)
        self.assertEqual(self.broadcast.call_count, 1)
        self.assertEqual(bridge.online_since(2, "Steve"), joined)
        self.leave(2)
        self.assertEqual(self.broadcast.call_count, 1)
        await asyncio.sleep(0.04)
        self.assertEqual(self.broadcast.call_count, 2)
        self.assertEqual(self.broadcast.call_args.args[2], "-Steve (1→0)")

    async def test_join_before_leave_and_duplicate_events(self):
        self.join(1)
        self.join(2)
        self.leave(1)
        self.leave(1)
        self.join(2)
        await asyncio.sleep(0.04)
        self.assertEqual(self.broadcast.call_count, 1)

    async def test_first_join_other_proxy_timeout_and_bots(self):
        self.leave(1)
        self.join(1, "Bot", "local")
        self.leave(1, "Bot")
        self.assertEqual(self.broadcast.call_count, 0)
        self.join(1)
        self.leave(1)
        self.join(3)
        self.assertEqual(self.broadcast.call_count, 2)
        await asyncio.sleep(0.04)
        self.assertEqual(self.broadcast.call_count, 3)
        self.leave(3)
        await asyncio.sleep(0.04)
        self.join(3)
        self.assertEqual(self.broadcast.call_count, 5)
