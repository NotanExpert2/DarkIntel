#!/usr/bin/env bash
# Build natively on Linux in an isolated Python environment.
set -euo pipefail
cd "$(dirname "$0")/.."
case "$(uname -m)" in
    x86_64) arch=amd64 ;;
    aarch64|arm64) arch=arm64 ;;
    *) echo "Build on x86-64 or ARM64 Linux." >&2; exit 1 ;;
esac
version="$(python -c 'from darkintel import VERSION; print(VERSION)')"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p dist
python -m PyInstaller --clean --noconfirm --log-level WARN --onedir --name DarkIntel \
    --distpath "$tmp/bin" --workpath "$tmp/work" --specpath "$tmp" --paths "$PWD" \
    --add-data "$PWD/examples/demo.json:examples" --add-data "$PWD/examples/public.json:examples" \
    --add-data "$PWD/INPUTS.md:." --add-data "$PWD/packaging/darkintel.svg:packaging" \
    --exclude-module tkinter --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick \
    --exclude-module PySide6.QtWebEngineCore packaging/launcher.py
app="$tmp/bin/DarkIntel"
cp packaging/NOTICE.txt packaging/darkintel.svg "$app/"
mkdir "$app/licenses"
cp /usr/share/common-licenses/{GPL-3,LGPL-3} "$app/licenses/"
python - "$app/licenses" <<'PY'
import pathlib, sys, sysconfig, shutil, importlib.metadata as md
out = pathlib.Path(sys.argv[1])
for name in ('pyinstaller', 'shiboken6', 'PySide6-Essentials', 'pypdf'):
    dist = md.distribution(name)
    for rel in dist.files or []:
        if rel.name.lower().startswith(('license', 'copying', 'notice')) and dist.locate_file(rel).is_file():
            shutil.copyfile(dist.locate_file(rel), out / (name + "-" + rel.name))
for src in (pathlib.Path(sysconfig.get_path('stdlib'))/'LICENSE.txt', pathlib.Path('/usr/share/doc/python3/copyright')):
    if src.is_file():
        shutil.copyfile(src, out/'Python.txt')
        break
PY
"$app/DarkIntel" --self-test
"$app/DarkIntel" --cli check examples/demo.json
name="DarkIntel-$version-linux-$arch"
tar -czf "dist/$name.tar.gz" -C "$tmp/bin" DarkIntel
pkg="$tmp/deb"
mkdir -p "$pkg"/{DEBIAN,opt,usr/bin,usr/share/applications,usr/share/icons/hicolor/scalable/apps}
mv "$app" "$pkg/opt/darkintel"
install -m 644 packaging/darkintel.desktop "$pkg/usr/share/applications/"
install -m 644 packaging/darkintel.svg "$pkg/usr/share/icons/hicolor/scalable/apps/"
ln -s /opt/darkintel/DarkIntel "$pkg/usr/bin/darkintel-desktop"
cat > "$pkg/DEBIAN/control" <<CONTROL
Package: darkintel-desktop
Version: $version
Architecture: $arch
Section: utils
Priority: optional
Maintainer: DarkIntel maintainers <NotanExpert2@users.noreply.github.com>
Homepage: https://github.com/NotanExpert2/DarkIntel
Installed-Size: $(du -sk "$pkg/opt" | cut -f1)
Depends: libc6 (>= 2.35), libstdc++6, libgl1, libegl1, libdbus-1-3, libfontconfig1, libx11-xcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xfixes0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon-x11-0, libgl1-mesa-dri, libglib2.0-0, tzdata, ca-certificates, xdg-utils
Description: Desktop reviewer for digital intelligence reports
 Compare reported fields, event windows and public records.
 Export local HTML reports with verifiable source receipts.
CONTROL
dpkg-deb --build --root-owner-group -Zgzip "$pkg" "dist/$name.deb"
dpkg-deb -x "dist/$name.deb" "$tmp/unpacked"
"$tmp/unpacked/opt/darkintel/DarkIntel" --self-test
