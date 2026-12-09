import asyncio
import json
import os
import signal
import stat
from pathlib import Path

import decky


PYTHON = "/usr/bin/python3"
RELAY = Path(__file__).with_name("relay.py")
RUNTIME = Path("/run/steamoverlayguard")
SETTINGS = Path("/var/lib/steamoverlayguard")


def private_directory(path):
    path.mkdir(mode=0o700, exist_ok=True)
    directory = path.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != 0 or directory.st_mode & 0o077:
        raise PermissionError(f"Le répertoire {path} doit être privé et appartenir à root.")


def kill_worker_group(worker):
    try:
        os.killpg(worker.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


class Plugin:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.worker = None
        self.reader = None
        self.status = {"enabled": False, "state": "off"}
        self.runtime = RUNTIME
        self.settings = SETTINGS
        self.autostart = False
        self.autostart_available = False
        self.env = os.environ.copy()
        for key in ("LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT", "PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE"):
            self.env.pop(key, None)
        self.env.update(PATH="/usr/sbin:/usr/bin", GSETTINGS_BACKEND="memory")
        self.ready = False

    async def _main(self):
        if os.geteuid() != 0:
            self.status = {"enabled": False, "state": "error", "detail": "Decky doit charger cette version avec les droits root."}
            return
        try:
            private_directory(self.runtime)
        except OSError as error:
            self.status = {"enabled": False, "state": "error", "detail": str(error)}
            return
        self.ready = True
        try:
            private_directory(self.settings)
            self.autostart = (self.settings / "autostart").is_file()
            self.autostart_available = True
        except OSError as error:
            decky.logger.error("SteamOverlayGuard : %s", error)
        if self.autostart:
            await self.set_enabled(True)
        else:
            await self.recover()

    async def _unload(self):
        await self.set_enabled(False)

    async def get_status(self):
        return {**self.status, "autostart": self.autostart, "autostart_available": self.autostart_available}

    async def set_autostart(self, enabled):
        if type(enabled) is not bool:
            raise TypeError("Le réglage de démarrage doit être un booléen.")
        async with self.lock:
            if not self.autostart_available:
                raise RuntimeError("Le réglage de démarrage est indisponible.")
            preference = self.settings / "autostart"
            if enabled:
                preference.touch(mode=0o600)
            else:
                preference.unlink(missing_ok=True)
            self.autostart = enabled
            return await self.get_status()

    async def set_enabled(self, enabled):
        if type(enabled) is not bool:
            raise TypeError("L’état du relais doit être un booléen.")
        async with self.lock:
            if not self.ready:
                return await self.get_status()
            if enabled and (self.worker is None or self.worker.returncode is not None or not self.status["enabled"]):
                if self.worker is not None:
                    await self.stop()
                await self.start()
            if not enabled:
                await self.stop()
            return await self.get_status()

    async def start(self):
        if not await self.recover():
            return
        try:
            self.worker = await asyncio.create_subprocess_exec(
                PYTHON, "-I", "-u", str(RELAY), str(self.runtime), "--steam-user", decky.DECKY_USER,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT, env=self.env, start_new_session=True,
            )
        except OSError as error:
            decky.logger.error("SteamOverlayGuard : %s", error)
            self.status = {"enabled": False, "state": "error", "detail": "Impossible de lancer le relais."}
            return
        self.status = {"enabled": True, "state": "waiting"}
        self.reader = asyncio.create_task(self.read_status(self.worker))

    async def read_status(self, worker):
        async for line in worker.stdout:
            try:
                status = json.loads(line)
                if not isinstance(status, dict) or type(status.get("enabled")) is not bool or status.get("state") not in (
                    "waiting", "guarding", "error",
                ):
                    raise ValueError("Invalid worker status")
            except ValueError:
                decky.logger.warning("SteamOverlayGuard : %s", line.decode(errors="replace").strip())
                continue
            if status.get("state") == "error":
                decky.logger.error("SteamOverlayGuard : %s", status.get("detail", "Erreur du relais."))
            if worker is self.worker:
                self.status = status
        await worker.wait()
        if worker is self.worker:
            # Keep cleanup out of the reader task that stop() joins under the lock.
            asyncio.create_task(self.worker_exited(worker))

    async def worker_exited(self, worker):
        async with self.lock:
            if worker is self.worker:
                if self.status["enabled"]:
                    self.status = {"enabled": False, "state": "error", "detail": "Le relais s’est arrêté."}
                await self.stop(show_off=False)

    async def stop(self, show_off=True):
        worker, self.worker = self.worker, None
        if worker:
            if worker.returncode is None:
                worker.stdin.close()
                try:
                    await asyncio.wait_for(worker.wait(), timeout=3)
                except asyncio.TimeoutError:
                    kill_worker_group(worker)
                    await worker.wait()
            if worker.returncode != 0:
                kill_worker_group(worker)
        if self.reader:
            await self.reader
            self.reader = None
        if await self.recover() and show_off:
            self.status = {"enabled": False, "state": "off"}

    async def recover(self):
        if not (self.runtime / "interception.json").exists():
            return True
        try:
            helper = await asyncio.create_subprocess_exec(
                PYTHON, "-I", str(RELAY), str(self.runtime), "--restore", env=self.env,
            )
            if await asyncio.wait_for(helper.wait(), timeout=3) == 0:
                return True
        except asyncio.TimeoutError:
            try:
                helper.kill()
            except ProcessLookupError:
                pass
            await helper.wait()
        except OSError as error:
            decky.logger.error("SteamOverlayGuard : %s", error)
        self.status = {"enabled": False, "state": "error", "detail": "Impossible de rétablir le mode InputPlumber précédent."}
        return False
