"""Build, size-check (< 60 MB), archive, and smoke-test SAP PyInstaller bundle."""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

MAX_BUNDLE_SIZE_MB = 60.0
ROOT_DIR = Path(__file__).resolve().parent.parent
SPEC_PATH = ROOT_DIR / "packaging" / "pyinstaller.spec"
ICON_PATH = ROOT_DIR / "src" / "sap" / "assets" / "icons" / "app_sap.ico"
DIST_DIR = ROOT_DIR / "dist"
BUILD_DIR = ROOT_DIR / "build"


def dir_size_bytes(path: Path) -> int:
    """Compute total byte size of all files under ``path``."""
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())


def create_portable_zip(bundle_dir: Path, zip_path: Path) -> Path:
    """Package the `--onedir` output into a compressed portable ZIP archive."""
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file_path in sorted(bundle_dir.rglob("*")):
            if file_path.is_file():
                arcname = Path(bundle_dir.name) / file_path.relative_to(bundle_dir)
                zf.write(file_path, arcname)
    return zip_path


def _ensure_output_unlocked(exe_path: Path) -> None:
    """Fail fast with a clear message if an older SAP.exe process locks dist/SAP/SAP.exe."""
    if not exe_path.exists():
        return
    try:
        with exe_path.open("r+b"):
            pass
    except OSError as exc:
        raise RuntimeError(
            f"Cannot overwrite '{exe_path}' because another running SAP.exe locks it. "
            "Close SAP.exe and re-run `uv run python packaging/build.py`."
        ) from exc


def _notify_windows_icon_cache() -> None:
    """Ask Windows Shell to refresh Explorer/shortcut icon caches after building SAP.exe."""
    if sys.platform != "win32":
        return
    with contextlib.suppress(Exception):
        windll = getattr(ctypes, "windll", None)
        if windll is not None:
            windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)


def run_build(*, check_smoke: bool = True) -> tuple[float, float]:
    """Run PyInstaller, verify < 60 MB target, create portable ZIP, and smoke-test SAP.exe."""
    if not ICON_PATH.is_file():
        raise FileNotFoundError(f"Required application icon missing: {ICON_PATH}")

    bundle_dir = DIST_DIR / "SAP"
    exe_path = bundle_dir / "SAP.exe"
    _ensure_output_unlocked(exe_path)

    pyinstaller_exe = Path(sys.executable).parent / "pyinstaller.exe"
    if not pyinstaller_exe.is_file():
        pyinstaller_exe = Path(shutil.which("pyinstaller") or "pyinstaller")

    cmd = [
        str(pyinstaller_exe),
        "--clean",
        "--noconfirm",
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR),
        str(SPEC_PATH),
    ]
    subprocess.run(cmd, cwd=str(ROOT_DIR), check=True)  # noqa: S603

    if not exe_path.is_file():
        raise FileNotFoundError(f"Expected built executable missing: {exe_path}")

    bundled_icon = bundle_dir / "_internal" / "sap" / "assets" / "icons" / "app_sap.ico"
    if not bundled_icon.is_file():
        raise FileNotFoundError(f"Expected bundled app icon missing: {bundled_icon}")
    _notify_windows_icon_cache()

    unpacked_mb = dir_size_bytes(bundle_dir) / (1024 * 1024)
    zip_path = create_portable_zip(bundle_dir, DIST_DIR / "SAP-win64-portable.zip")
    zipped_mb = zip_path.stat().st_size / (1024 * 1024)

    print(f"Bundle directory: {bundle_dir} ({unpacked_mb:.2f} MB)", flush=True)
    print(f"Portable archive: {zip_path} ({zipped_mb:.2f} MB)", flush=True)

    largest = sorted(
        (
            (f.stat().st_size / (1024 * 1024), f.relative_to(bundle_dir))
            for f in bundle_dir.rglob("*")
            if f.is_file()
        ),
        reverse=True,
    )[:10]
    for size_mb, rel in largest:
        print(f"  {size_mb:6.2f} MB  {rel}", flush=True)

    if zipped_mb >= MAX_BUNDLE_SIZE_MB:
        raise RuntimeError(
            f"Portable archive {zipped_mb:.2f} MB exceeds {MAX_BUNDLE_SIZE_MB:.0f} MB limit"
        )

    if check_smoke:
        smoke_appdata = BUILD_DIR / "smoke_appdata"
        smoke_appdata.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["LOCALAPPDATA"] = str(smoke_appdata)
        subprocess.run(  # noqa: S603
            [str(exe_path), "--smoke"],
            env=env,
            cwd=str(bundle_dir),
            timeout=30,
            check=True,
        )
        print("Frozen smoke suite (--smoke) passed cleanly!", flush=True)

    return unpacked_mb, zipped_mb


def main() -> int:
    """CLI entrypoint for packaging SAP."""
    parser = argparse.ArgumentParser(description="Build SAP Windows --onedir bundle")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip SAP.exe --smoke test")
    args = parser.parse_args()
    run_build(check_smoke=not args.skip_smoke)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
