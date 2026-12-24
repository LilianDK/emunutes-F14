#!/usr/bin/env bash
# Erzeugt die SBOMs (CycloneDX 1.6, JSON) der Python-Pakete von App und Audio-Dienst nach sbom/.
# Je Dienst wird eine frische virtuelle Umgebung mit requirements.txt gebaut und vollständig erfasst,
# also inklusive aller indirekten Abhängigkeiten mit Version, Lizenz und Paket-URL (purl).
# Aufruf aus dem Projektordner: tools/sbom.sh   (braucht Python 3.12 wie die Docker-Images, sonst python3)
set -euo pipefail
cd "$(dirname "$0")/.."
PY=$(command -v python3.12 || command -v python3)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

"$PY" -m venv "$WORK/tool"
"$WORK/tool/bin/pip" install -q "cyclonedx-bom==7.*"

for service in app audio; do
  "$PY" -m venv "$WORK/$service"
  "$WORK/$service/bin/pip" install -q --upgrade pip
  "$WORK/$service/bin/pip" install -q -r "$service/requirements.txt"
  "$WORK/tool/bin/cyclonedx-py" environment "$WORK/$service/bin/python" \
    --spec-version 1.6 --output-reproducible --of JSON -o "sbom/$service.cdx.json"
  # Hauptkomponente benennen (sonst steht dort nur "unknown")
  VERSION=$( [ "$service" = app ] && cat app/VERSION || echo "1.0.0" )
  "$PY" - "$service" "$VERSION" <<'PY'
import json, sys
service, version = sys.argv[1], sys.argv[2]
path = f"sbom/{service}.cdx.json"
bom = json.load(open(path))
bom["metadata"]["component"] = {"type": "application", "bom-ref": f"emunutes-f14-{service}",
                                 "name": f"emunutes-f14-{service}", "version": version,
                                 "licenses": [{"license": {"id": "MIT"}}]}
json.dump(bom, open(path, "w"), indent=2, ensure_ascii=False)
open(path, "a").write("\n")
print(f"{path}: {len(bom.get('components', []))} Pakete")
PY
done
