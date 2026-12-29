"""Decky lifecycle and status. The child owns all transient controller state."""
import asyncio
import json
import os
from pathlib import Path
import pwd
import time

import decky

VERSION = "0.2.6"
RESTART_WINDOW = 60
MAX_RESTARTS = 2


class Plugin:
    process = None
    status = {"state": "starting"}

    async def get_status(self):
        return self.status

    async def _publish(self, status):
        self.status = status
        decky.logger.info("Guard %s", status)
        try:
            await asyncio.wait_for(decky.emit("guard_status", status), 1)
        except Exception as error:
            decky.logger.warning("Guard UI unavailable %s", error)

    def __init__(self):
        self.closing = False
        self.lock = asyncio.Lock()
        self.started = False
        self.restarts = []

    async def _main(self):
        decky.logger.info("Waiting for Decky frontend")

    async def steam_ready(self):
        async with self.lock:
            if self.closing or self.started:
                return
            self.started = True
            await self._start()

    async def restart(self):
        async with self.lock:
            await self._stop()
            if not self.closing:
                self.started = True
                self.restarts.clear()
                await self._start()

    async def _start(self):
        await self._publish({"state": "starting"})
        try:
            await self._spawn()
        except Exception:
            await self._publish({"state": "offline"})
            raise

    async def _spawn(self):
        args = {}
        if os.geteuid() == 0:
            account = pwd.getpwnam(decky.DECKY_USER)
            if account.pw_uid == 0:
                raise RuntimeError("Desktop account required")
            args.update(user=account.pw_uid, group=account.pw_gid, extra_groups=[])
        # Decky drops supplementary groups. The session manager launches the
        # worker with the desktop user's ordinary InputPlumber permissions.
        uid = args.get("user", os.geteuid())
        runtime = f"/run/user/{uid}"
        env = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", XDG_RUNTIME_DIR=runtime,
                   DBUS_SESSION_BUS_ADDRESS=f"unix:path={runtime}/bus")
        self.process = await asyncio.create_subprocess_exec(
            "/usr/bin/systemd-run", "--user", "--pipe", "--wait", "--collect",
            "--quiet", "--property=ExitType=cgroup",
            "/usr/bin/python3", "-IBu", str(Path(__file__).with_name("guard.py")),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            env=env, **args)
        self.reader = asyncio.create_task(self._read(self.process))

    async def _read(self, child):
        try:
            async for line in child.stdout:
                if child is not self.process or self.closing:
                    break
                await self._publish(json.loads(line))
        except Exception:
            decky.logger.exception("Guard status stream failed")
        finally:
            child.stdin.close()
        # EOF can precede recovery. ExitType=cgroup waits for the helper too.
        code = await child.wait()
        async with self.lock:
            if self.closing or child is not self.process:
                return
            self.process = None
            now = time.monotonic()
            self.restarts = [t for t in self.restarts if now - t < RESTART_WINDOW]
            if len(self.restarts) >= MAX_RESTARTS:
                decky.logger.error("Guard exited (%s), manual restart required", code)
                await self._publish({"state": "offline"})
                return
            self.restarts.append(now)
            decky.logger.warning("Guard exited (%s), automatic restart %s/%s",
                                 code, len(self.restarts), MAX_RESTARTS)
            try:
                await self._start()
            except Exception:
                decky.logger.exception("Automatic restart failed")

    async def _stop(self):
        child, self.process = self.process, None
        if child:
            child.stdin.close()
            try:
                await asyncio.wait_for(child.wait(), 8)
            except asyncio.TimeoutError:
                child.kill()
                await child.wait()
            # The reader may already be waiting for our lifecycle lock.
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)

    async def _unload(self):
        self.closing = True
        async with self.lock:
            await self._stop()
