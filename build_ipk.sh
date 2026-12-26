#!/bin/sh
# Buduje w dist paczkę .ipk i plik latest.json, z którego wtyczka dowiaduje się o nowej wersji. Numer wersji pochodzi z src/Filmweb/version.py.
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
Maintainer: Bzyk83
Depends: enigma2
Description: Filmweb by Bzyk83 - ocena filmu lub serialu z filmweb.pl w opisie audycji
EOF
echo "2.0" > "$WORK/debian-binary"
(cd "$WORK/control" && tar --owner=0 --group=0 --numeric-owner -czf ../control.tar.gz ./control)
(cd "$WORK/data" && tar --owner=0 --group=0 --numeric-owner -czf ../data.tar.gz ./usr)
mkdir -p dist
rm -f dist/enigma2-plugin-extensions-filmweb_*_all.ipk  # W repozytorium zostaje tylko najnowsza paczka.
OUT="$PWD/dist/enigma2-plugin-extensions-filmweb_${VERSION}_all.ipk"
rm -f "$OUT"
(cd "$WORK" && ar rc "$OUT" debian-binary control.tar.gz data.tar.gz)
python3 - "$VERSION" "$OUT" <<'EOF'
import hashlib
import json
import os
import sys

version, package = sys.argv[1:]
with open(package, "rb") as source:
    digest = hashlib.sha256(source.read()).hexdigest()
with open("NOTES.txt", encoding="utf-8") as source:
    notes = source.read().strip()
with open("dist/latest.json", "w", encoding="utf-8") as target:
    json.dump({"version": version, "file": os.path.basename(package), "sha256": digest, "notes": notes}, target, ensure_ascii=False, indent=2)
EOF
echo "$OUT"
