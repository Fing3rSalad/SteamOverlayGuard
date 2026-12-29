# Steam Overlay Guard

**English** · [Français](README.fr.md)

**An experimental Decky plugin for the Lenovo Legion Go 2 running Bazzite in Game Mode.**

With Steam Input disabled, some games still respond to controller input while you navigate the Steam menu or Quick Access Menu (QAM). Browsing Decky settings can move your character or confirm a selection in the game. Steam Overlay Guard intercepts those inputs and forwards them to Steam, preserving the button prompts for your active controller.

This is especially useful for emulators and recompiled console games that need direct access to the DualSense Edge gyroscope. Steam Overlay Guard works on its own.

**Use only one relay.** [Legion Go 2 Controller](https://github.com/Fing3rSalad/legion-go-2-controller) includes per-game protection from version 1.4.0 onward. If you use that feature, uninstall the standalone plugin. If you prefer automatic protection without the full controller plugin, use this standalone version.

[Download the latest Decky release](https://github.com/Fing3rSalad/SteamOverlayGuard/releases/latest)

## Compatibility

| InputPlumber virtual target | Behavior |
| --- | --- |
| DualSense Edge (`ds5-edge`) | Automatic protection with PlayStation button prompts |
| Xbox Elite (`xbox-elite`) | Automatic protection with Xbox button prompts |
| Steam Deck (`deck-uhid`) | Always bypassed, including when switching targets in-game. Keep Steam Input enabled for this target. |
| Other targets, external controllers or multiple controllers | Unsupported |

Version 0.2.6 follows **the active virtual target**, regardless of the game's Steam Input setting. Protection applies to all games without a per-game switch. The plugin leaves controller targets, profiles and launch options untouched, including options managed by OptiMako.

Launch games through Steam as usual. The same mechanism can work with non-Steam shortcuts, emulators and Proton games. You do not need to install libraries in individual game folders. Testing on the Legion Go 2 covered Faceship, Super Mario Odyssey and Super Mario Galaxy. Compatibility may vary by game.

## Changes in 0.2.6

- Steam and QAM button presses follow the native route. Pressing the same button again should close the menu once without reopening it.
- After wake, the relay can recover from two resets to `Pass` within ten seconds if the same game, menu, controller and route remain active. A target change or native menu press cancels recovery.

## Install and verify

1. With Decky Loader installed, download **SteamOverlayGuard-v0.2.6.zip** from the [release assets](https://github.com/Fing3rSalad/SteamOverlayGuard/releases/tag/v0.2.6). GitHub's automatic “Source code” archives are for development.
2. Enable developer mode in Decky settings. Choose the option to install from a ZIP file and select the archive without extracting it.
3. Launch a game with either supported target. The relay starts automatically when the plugin loads. Open the QAM and go to **Decky → Steam Overlay Guard** to check its status.
4. At a safe point in the game, try the D-pad, left stick, Confirm, Back and shoulder buttons in both menus. Check that the game ignores menu navigation and responds again when you close each menu. With a DualSense Edge, check the gyro before and after each test.

To remove the plugin, close the game and uninstall Steam Overlay Guard through Decky.

## How it works and known limitations

The relay listens for X11 events from Big Picture and Gamescope, along with target changes and controller input over InputPlumber's D-Bus interface. It checks the foreground game and the controller Steam recognizes. When a menu takes focus, the relay switches the InputPlumber composite device from `Pass` to `GamepadOnly`. It forwards navigation to Steam as gamepad input without simulating keystrokes, then restores `Pass` when the menu closes. There is no continuous polling or time limit on open menus.

- Interception affects every application reading the composite device. Avoid running other tools that change its interception mode at the same time. The relay skips protection if routing is ambiguous, multiple games are active or controller prompts remain mismatched.
- The button press that opens the QAM may reach the game first. In Faceship, this can make the character jump. An input may also reach the game during wake-up, when switching away from the Steam Deck target or while the relay restarts. The gyro may remain active behind the overlay.
- If the relay crashes, a helper process tries to restore game controls. Decky allows two automatic restarts in a rolling 60-second window. After a third crash in that window, select **Restart relay** in Decky. The game can receive menu inputs while the relay is offline. Recovery requires InputPlumber to be available and cannot cover both processes failing simultaneously.
- The plugin relies on internal Steam interfaces that may change. It uses Steam's local debugger at `127.0.0.1:8080`, Xwayland on `:0`, Gamescope, InputPlumber and a transient systemd user unit. Your account must already have permission to change the interception mode. The plugin installs no Polkit rules or permanent services.

## Porting a fork to another handheld

I maintain this version for the Legion Go 2 only. I won't be supporting other models because I can't test them on real hardware. Forks are welcome. A port can be relatively straightforward if the handheld uses the same InputPlumber routing and Steam environment. No ROG Ally variant has been tested here.

1. On the target handheld, inspect `GamepadOrder` through the `org.shadowblip.InputPlumber` D-Bus service. Record the built-in composite device's exact name, interception mode, `TargetDevices` and `DbusDevices`. Verify that it exposes one virtual gamepad and one D-Bus route emitting `InputEvent` signals.
2. In [guard.py](guard.py), replace the `Lenovo Legion Go 2` name check in `detect()` with an explicit list of verified models. Keep the mode, D-Bus owner and routing checks. Keep `deck-uhid` excluded. For the same two virtual targets, start with the existing `TYPES` table.
3. Check the Big Picture window name, X11 display, button mappings and controller prompts. In Game Mode with a game running and the relay stopped, run `/usr/bin/python3 -IBu guard.py --check`. This read-only diagnostic should report `ready` before you test interception.
4. Verify that the device sends Steam and QAM presses natively when returning to `Pass`. The relay ignores `ui_guide` and `ui_quick` to avoid double toggles. If your device lacks this native route, adapt `Guard.event()` and the corresponding tests.
5. Test both menus on real hardware, including held buttons, gyro input, target changes, suspend and resume, reboot and crash recovery. If your composite device is number 0, use `inputplumber device 0 intercept get` to verify that it returns to `Pass`.

A USB or Bluetooth controller that bypasses InputPlumber requires a separate interception mechanism. Adding its name to the list alone will not work.

## Build and test

Use Node.js with npm and Python 3. The Linux relay also requires python-xlib, dbus-python, PyGObject, Soup 3, xwininfo and busctl.

```sh
npm ci
npx tsc --noEmit
npm run build
python3 -B -m unittest test_guard test_startup test_recovery
python3 package_release.py
```

The installable ZIP is in `build/`. Recovery tests use disposable processes on Linux and are skipped on other platforms.

## License

The original plugin code uses the [0BSD license](LICENSE). You may copy, modify, redistribute and integrate it into your own projects, including commercial ones.

The compiled frontend includes part of [@decky/api 1.1.3](https://github.com/SteamDeckHomebrew/loader-api) under [LGPL 2.1](LICENSE.DECKY). Dependencies retain their respective licenses. The ZIP includes the library sources in `source/decky-api/`. To rebuild with a modified version, replace the library in `node_modules/@decky/api` after running `npm ci`, then repeat the build and packaging steps.

The maintainer defined the behavior and tested it on his Legion Go 2. Codex (OpenAI) contributed to diagnostics, development and testing.
