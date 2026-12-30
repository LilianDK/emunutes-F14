#!/usr/bin/env bash
# Startet ein fertiges Image und prüft es: ohne Shell, ohne Root, einmal mit den Standardwerten des Images und
# einmal so abgeschottet wie im Helm-Chart (UID 10001, schreibgeschützt, ohne Capabilities).
# Aufruf: tools/smoke.sh app|audio <image>
set -euo pipefail
service=$1 image=$2
name="smoke-$service-$$"
work=$(mktemp -d)
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT
[ "$service" = app ] && port=8000 health=/healthz || { port=8001; health=/health; }

if docker run --rm --entrypoint /bin/sh "$image" -c true 2>/dev/null; then
  echo "Fehler: Das Image enthält eine Shell"; exit 1
fi
uid=$(docker run --rm --entrypoint python3 "$image" -c 'import os; print(os.getuid())')
[ "$uid" = 65532 ] || { echo "Fehler: Das Image läuft als UID $uid statt 65532"; exit 1; }

check_app() {   # legt eine Besprechung an und liest sie zurück: prüft den Datenordner
  local header="X-Workspace: 0123456789abcdef0123456789abcdef"
  curl -fsS -H "$header" -H 'Content-Type: application/json' -d '{"title":"Rauchtest"}' "$1/api/recordings"
  curl -fsS -H "$header" "$1/api/meetings" | grep -q Rauchtest
  curl -fsS "$1/" | grep -qi '<html'
}

check_audio() {   # wandelt übliche Formate um: prüft ffmpeg samt Bibliotheken
  local format codec
  for format in wav:pcm_s16le mp3:libmp3lame ogg:libopus webm:libopus flac:flac adts:aac matroska:aac; do
    codec=${format#*:} format=${format%%:*}
    docker run --rm --entrypoint ffmpeg "$image" -v error -f lavfi -i sine=duration=2:sample_rate=48000 \
      -c:a "$codec" -f "$format" pipe:1 > "$work/ton"
    curl -fsS -F "file=@$work/ton" "$1/split" -o "$work/teile.zip"
    python3 - "$work/teile.zip" "$format" <<'PY'
import json, sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
manifest = json.loads(z.read("manifest.json"))
assert 1.8 < manifest["duration"] < 2.3 and "0000.wav" in z.namelist(), manifest
print(sys.argv[2], "ok", manifest["duration"])
PY
  done
}

run() {
  docker run -d --name "$name" -p "127.0.0.1::$port" "$@" "$image" >/dev/null
  local url
  url="http://$(docker port "$name" "$port/tcp" | head -1)"
  for _ in $(seq 30); do
    curl -fsS "$url$health" >/dev/null 2>&1 && break
    sleep 1
  done
  curl -fsS "$url$health" && echo || { docker logs "$name"; exit 1; }
  "check_$service" "$url" || { docker logs "$name"; exit 1; }
  docker rm -f "$name" >/dev/null
}

echo "== Standardwerte des Images"
run
echo "== wie im Helm-Chart"
run --user 10001:10001 --read-only --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp:mode=1777 --tmpfs /data:mode=1777
echo "$service: alles in Ordnung"
