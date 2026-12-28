from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
datas = [(str(ROOT / "data" / "anchors"), "data/anchors"),
         (str(ROOT / "data" / "recipes.json"), "data"),
         (str(ROOT / "data" / "stash.json"), "data"),
         (str(ROOT / "data" / "rumours"), "data/rumours"),
         (str(ROOT / "ritual" / "overlay" / "fonts"), "ritual/overlay/fonts")]
binaries, hiddenimports = [], []
for package in ("dxcam", "windows_capture"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [str(ROOT / "packaging" / "engine.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "pytest", "PIL"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="ritual-engine",
    console=True,
    icon=str(ROOT / "launcher" / "build" / "icon.ico"),
)
COLLECT(exe, a.binaries, a.datas, name="ritual-engine")
