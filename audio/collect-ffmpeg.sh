#!/bin/sh
# Legt ffmpeg mit allen Bibliotheken, die im Laufzeit-Image fehlen, nach <ziel>.
# Dazu kommen die Paketangaben (/var/lib/dpkg/status.d), damit SBOM und Schwachstellen-Scanner
# die übernommenen Debian-Pakete weiter erkennen.
# Aufruf im Docker-Build: collect-ffmpeg.sh <Dateisystem des Laufzeit-Images> <ziel>
set -eu
base=$1
out=$2
libdir=/usr/lib/$(uname -m)-linux-gnu
status=/var/lib/dpkg/status.d
mkdir -p "$out/usr/bin" "$out$libdir" "$out$status"

package_info() {   # Paketangaben zu einer installierten Datei übernehmen
  file=$(realpath "$1")
  owner=$(dpkg-query -S "$file" 2>/dev/null || dpkg-query -S "${file#/usr}")
  name=${owner%%: *}
  [ -e "$base$status/${name%%:*}" ] || dpkg-query -s "$name" > "$out$status/${name%%:*}"
}

cp /usr/bin/ffmpeg "$out/usr/bin/ffmpeg"
package_info /usr/bin/ffmpeg

ldd /usr/bin/ffmpeg > /tmp/libs
if grep "not found" /tmp/libs; then exit 1; fi
awk '$2 == "=>" { print $1, $3 }' /tmp/libs > /tmp/pairs
while read -r name path; do
  # Was das Laufzeit-Image schon hat (libc, zlib …), bleibt unverändert
  [ -e "$base$libdir/$name" ] && continue
  cp -L "$path" "$out$libdir/$name"
  package_info "$path"
done < /tmp/pairs
echo "$(ls "$out$libdir" | wc -l) Bibliotheken aus $(ls "$out$status" | wc -l) Paketen übernommen"
