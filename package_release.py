from pathlib import Path
import json
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
FILES = ("package.json", "plugin.json", "main.py", "guard.py", "dist/index.js",
         "README.md", "README.fr.md", "LICENSE", "LICENSE.DECKY")


def main():
    if f'VERSION = "{VERSION}"' not in (ROOT / "main.py").read_text(encoding="utf-8"):
        raise SystemExit("Backend version mismatch")
    bundle = (ROOT / "dist/index.js").read_text(encoding="utf-8")
    if f"v{VERSION}" not in bundle or "guard_status" not in bundle or "set_menu" in bundle:
        raise SystemExit("Rebuild the Decky frontend")
    path = ROOT / "build" / f"SteamOverlayGuard-v{VERSION}.zip"
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path.with_suffix(".tmp"), "w", ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(ROOT / name, f"SteamOverlayGuard/{name}")
        # Ship the sources of the Decky API included by Rollup, plus the
        # frontend and build inputs needed to relink it with a modified copy.
        for name in ("src/index.tsx", "rollup.config.js", "package-lock.json", "tsconfig.json"):
            archive.write(ROOT / name, f"SteamOverlayGuard/source/{name}")
        api = ROOT / "node_modules/@decky/api"
        for name in ("package.json", "src/index.ts", "src/types.ts", "src/types.d.ts", "dist/index.js"):
            archive.write(api / name, f"SteamOverlayGuard/source/decky-api/{name}")
    path.with_suffix(".tmp").replace(path)
    print(path)


if __name__ == "__main__":
    main()
