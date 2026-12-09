import argparse
import fcntl
import json
import os
import pwd
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import gi

gi.require_version("Soup", "3.0")
from gi.repository import Gio, GLib, Soup


SERVICE = "org.shadowblip.InputPlumber"
COMPOSITE = "org.shadowblip.Input.CompositeDevice"
INPUT_INTERFACE = "org.shadowblip.Input.DBusDevice"
PROPERTIES = "org.freedesktop.DBus.Properties"
LOGIN_SERVICE = "org.freedesktop.login1"
LOGIN_MANAGER = "org.freedesktop.login1.Manager"
LOGIN_PATH = "/org/freedesktop/login1"
FOCUS_PROPERTIES = ("GAMESCOPE_FOCUSED_APP", "GAMESCOPE_FOCUSED_APP_GFX")
STEAM_WINDOW_PROPERTIES = ("STEAM_GAME", "STEAM_OVERLAY")
REPLY_TIMEOUT = 1.0
DUALSENSE = {"ds5", "ds5-edge"}
BUTTONS = {
    "ui_up": 9, "ui_down": 10, "ui_left": 11, "ui_right": 12,
    "ui_accept": 1, "ui_back": 2, "ui_l1": 5, "ui_r1": 6,
}
STEAM_NAVIGATION = """(() => {
  const controller = window.GamepadNavTree?.m_context?.m_controller ||
    window.FocusNavController || window.SteamUIStore?.NavigationManager;
  const source = controller?.m_rgGamepadInputSources?.find(
    item => item.m_eNavigationSourceType === 1 && item.m_nLastActiveControllerIndex >= 0
  );
  if (!source || typeof controller.OnButtonActionInternal !== 'function' ||
      !controller.GetActiveContext()?.m_LastActiveNavTree?.GetLastFocusedNode()) return false;
  const button = BUTTON;
  if (button === null) return true;
  const index = source.m_nLastActiveControllerIndex;
  try { controller.OnButtonActionInternal(true, button, 1, index, false); }
  finally { controller.OnButtonActionInternal(false, button, 1, index, false); }
  return true;
})()"""


def credentials(identity):
    if identity is None:
        return {}
    return {"user": identity.pw_uid, "group": identity.pw_gid, "extra_groups": []}


def command(*args, env=None, identity=None):
    return subprocess.check_output(args, timeout=1, env=env, text=True,
                                   stderr=subprocess.DEVNULL, **credentials(identity))


class InputPlumber:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)

    def call(self, service, path, interface, method, signature, args):
        return self.bus.call_sync(service, path, interface, method, GLib.Variant(signature, args),
                                  None, Gio.DBusCallFlags.NONE, 600, None).unpack()

    def owner(self):
        try:
            return self.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                             "GetNameOwner", "(s)", (SERVICE,))[0]
        except GLib.Error as error:
            if Gio.DBusError.get_remote_error(error) == "org.freedesktop.DBus.Error.NameHasNoOwner":
                return None
            raise

    def prop(self, owner, path, interface, name):
        return self.call(owner, path, PROPERTIES, "Get", "(ss)", (interface, name))[0]

    def set_mode(self, owner, path, value):
        self.call(owner, path, PROPERTIES, "Set", "(ssv)",
                  (COMPOSITE, "InterceptMode", GLib.Variant("u", value)))

    def find_dualsense(self, owner):
        if not owner:
            return []
        paths = command("busctl", "--list", "tree", SERVICE).splitlines()
        candidates = []
        for path in paths:
            if not re.fullmatch(r"/org/shadowblip/InputPlumber/CompositeDevice\d+", path):
                continue
            targets = self.prop(owner, path, COMPOSITE, "TargetDevices")
            if not any(self.prop(owner, target, "org.shadowblip.Input.Target", "DeviceType") in DUALSENSE
                       for target in targets):
                continue
            events = self.prop(owner, path, COMPOSITE, "DbusDevices")
            if events:
                candidates.append((path, frozenset(events)))
        return candidates

    def restore(self, receipt):
        owner, path = receipt["owner"], receipt["path"]
        if self.owner() != owner:
            return
        try:
            current = self.prop(owner, path, COMPOSITE, "InterceptMode")
        except GLib.Error as error:
            if Gio.DBusError.get_remote_error(error) in {
                "org.freedesktop.DBus.Error.UnknownObject", "org.freedesktop.DBus.Error.UnknownInterface",
                "org.freedesktop.DBus.Error.UnknownMethod",
            }:
                return
            raise
        if current == 3:
            self.set_mode(owner, path, receipt["previous"])
            if self.prop(owner, path, COMPOSITE, "InterceptMode") != receipt["previous"]:
                raise RuntimeError("Mode InputPlumber non rétabli.")


class PropertyWatch:
    def __init__(self, environment, identity, target, names, on_change):
        self.on_change = on_change
        self.names = set(names)
        self.buffer = b""
        self.values = {}
        self.process = subprocess.Popen(("stdbuf", "-oL", "xprop", "-spy", *target, *names),
                                        env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, **credentials(identity))
        descriptor = self.process.stdout.fileno()
        os.set_blocking(descriptor, False)
        self.source = GLib.io_add_watch(descriptor, GLib.PRIORITY_HIGH,
                                        GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR | GLib.IO_NVAL, self.read)

    def read(self, descriptor, condition):
        try:
            data = os.read(descriptor, 16384)
        except BlockingIOError:
            return GLib.SOURCE_CONTINUE
        except OSError:
            data = b""
        changed = False
        if data:
            lines = (self.buffer + data).split(b"\n")
            self.buffer = lines.pop()
            for line in lines:
                text = line.decode(errors="replace")
                name = re.split(r"[(: ]", text, maxsplit=1)[0]
                if name in self.names and self.values.get(name) != text:
                    self.values[name] = text
                    changed = True
        if not data or condition & (GLib.IO_ERR | GLib.IO_NVAL):
            self.source = None
            self.close()
            self.on_change()
            return GLib.SOURCE_REMOVE
        if changed:
            self.on_change()
        return GLib.SOURCE_CONTINUE

    def close(self):
        if self.source is not None:
            GLib.source_remove(self.source)
            self.source = None
        self.process.stdout.close()
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=0.15)
            except subprocess.TimeoutExpired:
                self.process.kill()


class SteamDisplay:
    def __init__(self, steam_user=None):
        self.on_change = None
        self.focus_watch = None
        self.menu_watch = None
        self.watch_after = {}
        self.reset()
        self.identity = pwd.getpwnam(steam_user) if steam_user else None
        self.environment = os.environ.copy()
        if self.identity:
            if self.identity.pw_uid == 0:
                raise RuntimeError("Le compte de la session Steam ne peut pas être root.")
            self.environment = {"HOME": self.identity.pw_dir, "PATH": "/usr/bin"}

    def reset(self):
        self.clear_watch("focus_watch")
        self.clear_watch("menu_watch")
        self.display = None
        self.window = None
        self.search_after = 0

    def clear_watch(self, attribute):
        watch = getattr(self, attribute)
        if watch is not None and watch.source is not None:
            watch.close()
        setattr(self, attribute, None)

    def ensure_watch(self, attribute, target, names):
        watch = getattr(self, attribute)
        now = time.monotonic()
        if self.on_change is None or (watch is not None and watch.source is not None) or now < self.watch_after.get(attribute, 0):
            return
        self.watch_after[attribute] = now + 2
        environment = {**self.environment, "DISPLAY": self.display}
        try:
            setattr(self, attribute, PropertyWatch(environment, self.identity, target, names, self.on_change))
        except OSError:
            # The slower check still works if the watch process cannot start.
            pass

    def x11(self, display, *args):
        return command(*args, env={**self.environment, "DISPLAY": display}, identity=self.identity)

    @staticmethod
    def properties(output):
        return {key: int(value) for key, value in re.findall(r"^(\w+)\(CARDINAL\) = (\d+)$", output, re.M)}

    def query(self, display, *args):
        return self.properties(self.x11(display, "xprop", *args))

    def focus(self, display):
        return self.query(display, "-root", *FOCUS_PROPERTIES)

    def find_steam_window(self):
        windows = self.x11(self.display, "xwininfo", "-root", "-tree")
        idle = None
        for window in re.findall(r"^\s+(0x[0-9a-f]+).*steamwebhelper", windows, re.M | re.I):
            props = self.query(self.display, "-id", window, *STEAM_WINDOW_PROPERTIES)
            if props.get("STEAM_GAME") != 769 or "STEAM_OVERLAY" not in props:
                continue
            if props["STEAM_OVERLAY"] == 1:
                return window, True
            if idle is None:
                idle = window
        return idle, False

    def overlay_open(self):
        try:
            if not self.display:
                if time.monotonic() < self.search_after:
                    return False
                displays = [f":{path.name[1:]}" for path in sorted(Path("/tmp/.X11-unix").glob("X[0-9]*"))]
                for display in displays:
                    try:
                        if "GAMESCOPE_FOCUSED_APP" in self.focus(display):
                            self.display = display
                            break
                    except (OSError, subprocess.SubprocessError):
                        continue
            if not self.display:
                self.search_after = time.monotonic() + 2
                return False
            focus = self.focus(self.display)
            if "GAMESCOPE_FOCUSED_APP" not in focus:
                self.reset()
                return False
            self.ensure_watch("focus_watch", ("-root",), FOCUS_PROPERTIES)
            in_overlay = (focus.get("GAMESCOPE_FOCUSED_APP") == 769
                          and focus.get("GAMESCOPE_FOCUSED_APP_GFX") not in (None, 0, 769))
            if self.window:
                props = self.query(self.display, "-id", self.window, *STEAM_WINDOW_PROPERTIES)
                if props.get("STEAM_GAME") == 769:
                    self.ensure_watch("menu_watch", ("-id", self.window), STEAM_WINDOW_PROPERTIES)
                    if not in_overlay or props.get("STEAM_OVERLAY") == 1:
                        return in_overlay
                else:
                    self.clear_watch("menu_watch")
                    self.window = None
            if (not in_overlay and self.on_change is None) or time.monotonic() < self.search_after:
                return False
            self.search_after = time.monotonic() + 1
            window, menu_open = self.find_steam_window()
            if window is not None and window != self.window:
                self.clear_watch("menu_watch")
                self.watch_after.pop("menu_watch", None)
                self.window = window
                self.ensure_watch("menu_watch", ("-id", window), STEAM_WINDOW_PROPERTIES)
            return in_overlay and menu_open
        except (OSError, subprocess.SubprocessError):
            self.reset()
        return False


def steam_socket_url():
    with build_opener(ProxyHandler({})).open("http://127.0.0.1:8080/json/list", timeout=0.6) as response:
        pages = json.load(response)
    url = next((page.get("webSocketDebuggerUrl", "") for page in pages
                if page.get("title") == "SharedJSContext"), "")
    parsed = urlsplit(url)
    if parsed.scheme != "ws" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.port != 8080:
        raise RuntimeError("Contexte Steam Decky introuvable.")
    return url


class Relay:
    def __init__(self, plumber, runtime, steam_user=None):
        self.plumber = plumber
        self.display = SteamDisplay(steam_user)
        self.receipt_file = runtime / "interception.json"
        self.session = Soup.Session(timeout=1)
        self.loop = GLib.MainLoop()
        self.connection = None
        self.connecting = None
        self.retry_after = time.monotonic() + 0.3
        self.owner = None
        self.path = None
        self.targets = frozenset()
        self.pressed = set()
        self.request_id = 0
        self.pending = {}
        self.status = None
        self.armed = False
        self.sleeping = False
        self.check_source = None
        self.check_at = 0

    def request_check(self, delay_ms=0):
        deadline = time.monotonic() + delay_ms / 1000
        if self.check_source is not None:
            if self.check_at <= deadline:
                return
            GLib.source_remove(self.check_source)
        self.check_at = deadline
        self.check_source = GLib.timeout_add(delay_ms, self.run_check)

    def run_check(self):
        self.check_source = None
        self.tick()
        return GLib.SOURCE_REMOVE

    def report(self, state, detail=None):
        status = {"enabled": state != "error", "state": state}
        if detail:
            status["detail"] = detail
        if status != self.status:
            self.status = status
            print(json.dumps(status), flush=True)

    def restore(self):
        self.armed = False
        self.pressed.clear()
        if self.receipt_file.exists():
            self.plumber.restore(json.loads(self.receipt_file.read_text()))
            self.receipt_file.unlink()

    def tick(self):
        if self.sleeping:
            return GLib.SOURCE_CONTINUE
        try:
            if not self.armed and self.receipt_file.exists():
                if time.monotonic() < self.retry_after:
                    return GLib.SOURCE_CONTINUE
                self.restore()
            oldest = next(iter(self.pending.values()), None)
            if oldest is not None:
                remaining = oldest[1] + REPLY_TIMEOUT - time.monotonic()
                if remaining <= 0:
                    self.defer("Reconnexion à l’interface Steam.")
                    return GLib.SOURCE_CONTINUE
                self.request_check(max(1, int(remaining * 1000) + 1))
            if not self.display.overlay_open():
                if self.armed:
                    self.restore()
                self.report("waiting")
            elif self.armed:
                if self.plumber.prop(self.owner, self.path, COMPOSITE, "InterceptMode") != 3:
                    self.restore()
                    self.report("waiting", "InputPlumber a repris la main.")
                    self.retry_after = time.monotonic() + 1
            elif not self.pending and not self.connecting:
                remaining = self.retry_after - time.monotonic()
                if remaining > 0:
                    self.request_check(max(1, int(remaining * 1000) + 1))
                else:
                    self.prepare_overlay()
        except (GLib.Error, subprocess.SubprocessError) as error:
            return self.handle_connection_error(error)
        except (OSError, RuntimeError) as error:
            self.fail(error)
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def prepare_overlay(self):
        self.retry_after = time.monotonic() + 1
        self.owner = self.plumber.owner()
        candidates = self.plumber.find_dualsense(self.owner)
        if len(candidates) != 1:
            self.report("waiting", "Une DualSense ou DualSense Edge virtuelle doit être active dans InputPlumber.")
            return
        self.path, self.targets = candidates[0]
        if self.plumber.prop(self.owner, self.path, COMPOSITE, "InterceptMode") != 1:
            self.report("waiting", "En attente du mode normal d’InputPlumber.")
            return
        if self.connection:
            self.send(None)
            return
        try:
            url = steam_socket_url()
        except (OSError, ValueError, RuntimeError):
            self.report("waiting", "Interface Big Picture indisponible.")
            return
        attempt = Gio.Cancellable()
        self.connecting = attempt
        self.session.websocket_connect_async(Soup.Message.new("GET", url), None, None, 0, attempt,
                                             self.connected, attempt)

    def connected(self, session, result, attempt):
        current = attempt is self.connecting
        if current:
            self.connecting = None
        try:
            connection = session.websocket_connect_finish(result)
        except GLib.Error:
            if current:
                self.report("waiting", "Interface Big Picture indisponible.")
            return
        if not current or self.sleeping:
            connection.close(1000, None)
            return
        self.connection = connection
        self.connection.connect("message", self.on_message)
        self.connection.connect("closed", self.on_close)
        self.send(None)

    def send(self, button):
        connection = self.connection
        if connection is None or connection.get_state() != Soup.WebsocketState.OPEN:
            self.defer("Reconnexion à l’interface Steam.")
            return False
        self.request_id += 1
        self.pending[self.request_id] = (button, time.monotonic())
        try:
            connection.send_text(json.dumps({
                "id": self.request_id, "method": "Runtime.evaluate",
                "params": {"expression": STEAM_NAVIGATION.replace("BUTTON", json.dumps(button)), "returnByValue": True},
            }))
        except GLib.Error:
            self.defer("Reconnexion à l’interface Steam.")
            return False
        self.request_check(int(REPLY_TIMEOUT * 1000) + 1)
        return True

    def on_message(self, connection, _kind, data):
        if connection is not self.connection:
            return
        response = json.loads(data.get_data())
        request = self.pending.pop(response.get("id"), None)
        if request is None:
            return
        ready = response.get("result", {}).get("result", {}).get("value") is True
        try:
            if not ready:
                self.restore()
                self.report("waiting", "Steam n’a pas de navigation manette active.")
            elif request[0] is None and self.display.overlay_open():
                self.arm()
        except GLib.Error as error:
            self.handle_connection_error(error)
        except (OSError, RuntimeError) as error:
            self.fail(error)

    def arm(self):
        previous = self.plumber.prop(self.owner, self.path, COMPOSITE, "InterceptMode")
        if previous != 1:
            return
        receipt = {"owner": self.owner, "path": self.path, "previous": previous}
        temporary = self.receipt_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(receipt))
        temporary.replace(self.receipt_file)
        self.plumber.set_mode(self.owner, self.path, 3)
        if self.plumber.prop(self.owner, self.path, COMPOSITE, "InterceptMode") != 3:
            raise RuntimeError("Le mode d’interception n’a pas été activé.")
        self.armed = True
        self.report("guarding")

    def on_event(self, _bus, sender, path, _interface, _member, parameters, *_unused):
        if not self.armed or sender != self.owner or path not in self.targets:
            return
        name, value = parameters.unpack()
        button = BUTTONS.get(name)
        if button is None:
            return
        if value <= 0.5:
            self.pressed.discard(name)
        elif name not in self.pressed and len(self.pending) < 8:
            if not self.display.overlay_open():
                self.request_check()
            elif self.send(button):
                self.pressed.add(name)

    def on_mode_changed(self, _bus, sender, path, _interface, _member, parameters, *_unused):
        if not self.armed or sender != self.owner or path != self.path:
            return
        interface, changed, invalidated = parameters.unpack()
        if interface == COMPOSITE and (changed.get("InterceptMode", 3) != 3 or "InterceptMode" in invalidated):
            self.request_check()

    def on_close(self, connection):
        if self.connection is not connection:
            return
        self.connection = None
        self.defer("Reconnexion à l’interface Steam.")

    def on_sleep(self, _bus, _sender, _path, _interface, _member, parameters, *_unused):
        self.sleeping = parameters.unpack()[0]
        detail = "Relais suspendu pendant la veille." if self.sleeping else "Reconnexion après la veille."
        self.defer(detail)
        self.display.reset()

    def handle_connection_error(self, error):
        if "Not authorized" in str(error) or "Authentication required" in str(error):
            self.fail(error)
            return GLib.SOURCE_REMOVE
        self.defer("Reconnexion à InputPlumber.")
        return GLib.SOURCE_CONTINUE

    def defer(self, detail):
        self.retry_after = time.monotonic() + 1
        try:
            self.drop_connection()
        except GLib.Error:
            # Keep the receipt and retry restoration before arming another overlay.
            pass
        except (OSError, RuntimeError) as error:
            self.fail(error)
            return
        self.report("waiting", detail)
        if not self.sleeping:
            self.request_check(1000)

    def drop_connection(self):
        attempt, self.connecting = self.connecting, None
        if attempt:
            attempt.cancel()
        connection, self.connection = self.connection, None
        self.pending.clear()
        try:
            self.restore()
        finally:
            if connection is not None and connection.get_state() == Soup.WebsocketState.OPEN:
                connection.close(1000, None)

    def fail(self, error):
        self.report("error", str(error))
        self.loop.quit()

    def run(self):
        for tool in ("busctl", "xprop", "xwininfo", "stdbuf"):
            if not shutil.which(tool):
                raise RuntimeError(f"Outil système introuvable : {tool}")
        bus = self.plumber.bus
        subscription = bus.signal_subscribe(None, INPUT_INTERFACE, "InputEvent", None, None,
                                            Gio.DBusSignalFlags.NONE, self.on_event)
        mode_subscription = bus.signal_subscribe(None, PROPERTIES, "PropertiesChanged", None, COMPOSITE,
                                                 Gio.DBusSignalFlags.NONE, self.on_mode_changed)
        sleep_subscription = bus.signal_subscribe(LOGIN_SERVICE, LOGIN_MANAGER, "PrepareForSleep", LOGIN_PATH,
                                                  None, Gio.DBusSignalFlags.NONE, self.on_sleep)
        GLib.io_add_watch(sys.stdin.fileno(), GLib.PRIORITY_DEFAULT,
                          GLib.IO_HUP | GLib.IO_ERR | GLib.IO_NVAL, lambda *_: self.loop.quit())
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, self.loop.quit)
        self.report("waiting")
        self.display.on_change = self.request_check
        self.request_check()
        watchdog = GLib.timeout_add_seconds(2, self.tick)
        try:
            self.loop.run()
        finally:
            watchdog_source = GLib.MainContext.default().find_source_by_id(watchdog)
            if watchdog_source is not None:
                watchdog_source.destroy()
            if self.check_source is not None:
                GLib.source_remove(self.check_source)
                self.check_source = None
            bus.signal_unsubscribe(sleep_subscription)
            bus.signal_unsubscribe(mode_subscription)
            bus.signal_unsubscribe(subscription)
            try:
                self.drop_connection()
            finally:
                self.display.reset()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime", type=Path, nargs="?")
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--steam-user")
    args = parser.parse_args()
    plumber = InputPlumber()
    if args.probe:
        owner = plumber.owner()
        print(json.dumps({"dualsense_devices": len(plumber.find_dualsense(owner)),
                          "steam_context": bool(steam_socket_url()),
                          "overlay_open": SteamDisplay(args.steam_user).overlay_open()}))
        return
    with (args.runtime / "relay.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        relay = Relay(plumber, args.runtime, args.steam_user)
        relay.restore()
        if not args.restore:
            relay.run()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({"enabled": False, "state": "error", "detail": str(error)}), flush=True)
        sys.exit(1)
