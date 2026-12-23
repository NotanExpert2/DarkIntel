"""Build two launchers with one shared, relocatable runtime."""
from pathlib import Path
import struct
from PyInstaller.utils.hooks import collect_data_files
from PySide6.QtCore import QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(SPECPATH).parent
icon_path = Path(workpath) / "DarkIntel.ico"
icon_path.parent.mkdir(exist_ok=True, parents=True)


def windows_icon(path):
    renderer = QSvgRenderer(str(root / "packaging/darkintel.svg"))
    assert renderer.isValid()
    images = []
    for side in (16, 24, 32, 48, 64, 128, 256):
        image = QImage(side, side, QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        renderer.render(painter)
        painter.end()
        data = QByteArray()
        stream = QBuffer(data)
        stream.open(QIODevice.WriteOnly)
        assert image.save(stream, "PNG")
        stream.close()
        images.append((side % 256, bytes(data)))
    with path.open("wb") as handle:
        handle.write(struct.pack("<HHH", 0, 1, len(images)))
        offset = 6 + len(images) * 16
        for size, data in images:
            handle.write(struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(data), offset))
            offset += len(data)
        for _, data in images:
            handle.write(data)


windows_icon(icon_path)
assets = [(str(root / name), dest) for name, dest in [
    ("INPUTS.md", "."), ("examples/demo.json", "examples"),
    ("examples/public.json", "examples"), ("packaging/darkintel.svg", "packaging")]]
a = Analysis([str(root / "packaging/launcher.py")], pathex=[str(root)],
             binaries=[], datas=assets + collect_data_files("tzdata"),
             hiddenimports=["tzdata", "tzdata.zoneinfo", "PySide6.QtSvg"],
             excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore"],
             noarchive=False)
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DarkIntel",
          icon=str(icon_path), console=False, upx=False, disable_windowed_traceback=True)
cli = EXE(pyz, a.scripts, [], exclude_binaries=True, name="DarkIntelCLI",
          icon=str(icon_path), console=True, upx=False)
output = COLLECT(gui, cli, a.binaries, a.datas, upx=False, name="DarkIntel")
