import asyncio
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

with patch.dict(sys.modules, {"decky": MagicMock(), "pwd": MagicMock()}):
    import main


class Startup(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.plugin = main.Plugin()
        self.plugin._publish = AsyncMock()
        self.child = MagicMock(returncode=None)
        async def spawn():
            await asyncio.sleep(0)
            self.plugin.process = self.child
        self.plugin._spawn = AsyncMock(side_effect=spawn)

    async def test_decky_first(self):
        await self.plugin._main()
        self.plugin._spawn.assert_not_called()
        await asyncio.gather(self.plugin.steam_ready(), self.plugin.steam_ready())
        self.plugin._spawn.assert_awaited_once()

    async def test_steam_first(self):
        await self.plugin.steam_ready()
        await self.plugin._main()
        self.plugin._spawn.assert_awaited_once()

    async def test_unloaded(self):
        await self.plugin._unload()
        await self.plugin.steam_ready()
        self.plugin._spawn.assert_not_called()

    async def test_failed_spawn(self):
        self.plugin._spawn.side_effect = OSError()
        with self.assertRaises(OSError):
            await self.plugin.steam_ready()
        self.plugin._publish.assert_awaited_with({"state": "offline"})


class Recovery(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.plugin = main.Plugin()
        self.plugin._publish = AsyncMock()
        self.children = []

        async def launch(*args, **kwargs):
            child = MagicMock()
            child.stdout = asyncio.StreamReader()
            child.done = asyncio.Event()
            child.wait = child.done.wait
            self.children.append(child)
            return child

        for obj, target, value in ((asyncio, "create_subprocess_exec", launch),
                                   (main.os, "geteuid", lambda: 1000), (main, "time", MagicMock())):
            mock = patch.object(obj, target, value, create=True)
            mock.start()
            self.addCleanup(mock.stop)
        main.time.monotonic.return_value = 100
        await self.plugin.steam_ready()

    async def crash(self):
        child = self.children[-1]
        child.stdout.feed_eof()
        child.done.set()
        await asyncio.wait_for(self.plugin.reader, 1)

    async def test_wait_for_helper(self):
        child = self.children[-1]
        child.stdout.feed_eof()
        await asyncio.sleep(0)
        child.stdin.close.assert_called_once()
        self.assertEqual(len(self.children), 1)
        child.done.set()
        await self.plugin.reader
        self.assertEqual(len(self.children), 2)

    async def test_limit_and_manual_reset(self):
        for _ in range(3):
            await self.crash()
        self.plugin._publish.assert_awaited_with({"state": "offline"})
        await self.plugin.steam_ready()
        self.assertEqual(len(self.children), 3)
        await self.plugin.restart()
        await self.crash()
        self.assertEqual(len(self.children), 5)

    async def test_rolling_window(self):
        for now in (100, 145, 160, 161):
            main.time.monotonic.return_value = now
            await self.crash()
        self.assertEqual(self.plugin.restarts, [145, 160])
        self.assertIsNone(self.plugin.process)

    async def test_intentional_stop(self):
        self.children[-1].done.set()
        await asyncio.wait_for(self.plugin.restart(), 1)
        self.children[-1].done.set()
        await asyncio.wait_for(self.plugin._unload(), 1)
        self.assertEqual(len(self.children), 2)
        self.assertEqual(self.plugin.restarts, [])

    async def test_unload_during_exit(self):
        child = self.children[-1]
        child.stdout.feed_eof()
        await asyncio.sleep(0)
        shutdown = asyncio.create_task(self.plugin._unload())
        await asyncio.sleep(0)
        child.done.set()
        await asyncio.wait_for(shutdown, 1)
        self.assertEqual(len(self.children), 1)
        self.assertIsNone(self.plugin.process)

    async def test_auto_spawn_error(self):
        self.plugin._spawn = AsyncMock(side_effect=OSError())
        await self.crash()
        self.plugin._publish.assert_awaited_with({"state": "offline"})
        self.plugin._spawn.assert_awaited_once()
