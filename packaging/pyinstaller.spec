# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir specification for SAP (target < 60 MB)."""

import re
import sys
from pathlib import Path

ROOT_DIR = Path(SPECPATH).resolve().parent
SRC_DIR = ROOT_DIR / "src"
SAP_DIR = SRC_DIR / "sap"

_init_text = (SAP_DIR / "__init__.py").read_text(encoding="utf-8")
_ver_match = re.search(r'__version__\s*=\s*"([^"]+)"', _init_text)
APP_VERSION = _ver_match.group(1) if _ver_match else "1.1.2"
_ver_parts = [int(p) for p in APP_VERSION.split(".") if p.isdigit()]
while len(_ver_parts) < 4:
    _ver_parts.append(0)
APP_VERSION_TUPLE = tuple(_ver_parts[:4])

_WIN_VERSION_INFO = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VSVersionInfo,
        VarFileInfo,
        VarStruct,
    )

    _WIN_VERSION_INFO = VSVersionInfo(
        ffi=FixedFileInfo(
            filevers=APP_VERSION_TUPLE,
            prodvers=APP_VERSION_TUPLE,
            mask=0x3F,
            flags=0x0,
            OS=0x40004,
            fileType=0x1,
            subtype=0x0,
            date=(0, 0),
        ),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        "040904B0",
                        [
                            StringStruct("CompanyName", "SAP"),
                            StringStruct("FileDescription", "SAP — Local-First Work Platform"),
                            StringStruct("FileVersion", APP_VERSION),
                            StringStruct("InternalName", "SAP"),
                            StringStruct("OriginalFilename", "SAP.exe"),
                            StringStruct("ProductName", "SAP"),
                            StringStruct("ProductVersion", APP_VERSION),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )

datas = [
    (str(SAP_DIR / "presentation" / "i18n" / "locales" / "*.json"), "sap/presentation/i18n/locales"),
    (str(SAP_DIR / "presentation" / "themes" / "*.qss"), "sap/presentation/themes"),
    (str(SAP_DIR / "assets" / "icons" / "*"), "sap/assets/icons"),
    (str(SAP_DIR / "assets" / "wordlists" / "*"), "sap/assets/wordlists"),
]

hiddenimports = [
    "argon2",
    "argon2.low_level",
    "_argon2_cffi_bindings",
    "_cffi_backend",
    "zxcvbn",
    "msoffcrypto",
    "msoffcrypto.format.ooxml",
    "openpyxl",
    "markdown_it",
    "mdurl",
]

excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebChannel",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQml",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DExtras",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSql",
    "PySide6.QtNetwork",
    "PySide6.QtTest",
    "PySide6.QtDBus",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "tkinter",
    "unittest",
    "pydoc",
    "onnxruntime",
    "cv2",
    "numpy",
    "sap.plugins",
]

a = Analysis(
    [str(SAP_DIR / "main.py")],
    pathex=[str(SRC_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

# Prune unneeded Qt translation packs, heavy software OpenGL renderer, and unused plugins
_EXCLUDED_BINARY_PREFIXES = (
    "opengl32sw",
    "d3dcompiler",
    "qt6pdf",
    "qt6qml",
    "qt6quick",
    "qt6network",
    "qt6opengl",
    "qt6virtualkeyboard",
    "qdirect2d",
)
a.binaries = [
    entry
    for entry in a.binaries
    if not Path(entry[0]).name.lower().startswith(_EXCLUDED_BINARY_PREFIXES)
]
a.datas = [
    entry
    for entry in a.datas
    if not entry[0].replace("\\", "/").startswith("PySide6/translations/")
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SAP",
    icon=str(SAP_DIR / "assets" / "icons" / "app_sap.ico"),
    version=_WIN_VERSION_INFO,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SAP",
)
