# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller --onedir specification for SAP (target < 60 MB)."""

from pathlib import Path

ROOT_DIR = Path(SPECPATH).resolve().parent
SRC_DIR = ROOT_DIR / "src"
SAP_DIR = SRC_DIR / "sap"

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
