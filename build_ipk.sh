#!/bin/sh
# Buduje pakiet .ipk z katalogu src. Numer wersji pochodzi z src/Filmweb/version.py.
# Użycie: sh build_ipk.sh
set -e
cd "$(dirname "$0")"
VERSION="$(cut -d'"' -f2 src/Filmweb/version.py)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
TARGET="$WORK/data/usr/lib/enigma2/python/Plugins/Extensions/Filmweb"
mkdir -p "$TARGET" "$WORK/control"
cp src/Filmweb/*.py src/Filmweb/setup.xml src/Filmweb/plugin.png "$TARGET/"
find "$WORK/data" -type d -exec chmod 755 {} +
find "$WORK/data" -type f -exec chmod 644 {} +
cat > "$WORK/control/control" <<EOF
Package: enigma2-plugin-extensions-filmweb
Version: $VERSION
Architecture: all
Section: extra
Priority: optional
Maintainer: Filmweb plugin
Depends: enigma2
Description: Ocena filmu lub serialu z filmweb.pl w opisie audycji
EOF
echo "2.0" > "$WORK/debian-binary"
(cd "$WORK/control" && tar --owner=0 --group=0 --numeric-owner -czf ../control.tar.gz ./control)
(cd "$WORK/data" && tar --owner=0 --group=0 --numeric-owner -czf ../data.tar.gz ./usr)
OUT="$PWD/enigma2-plugin-extensions-filmweb_${VERSION}_all.ipk"
rm -f "$OUT"
(cd "$WORK" && ar rc "$OUT" debian-binary control.tar.gz data.tar.gz)
echo "$OUT"
