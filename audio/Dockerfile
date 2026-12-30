# Docker Hardened Images (kostenlos, brauchen aber einmalig eine Anmeldung): docker login dhi.io
FROM dhi.io/uv:0-debian13 AS uv

# Laufzeit-Basis: ohne Shell und Paketmanager, läuft als Benutzer nonroot (65532)
FROM dhi.io/python:3.12-debian13 AS runtime

# Bau-Stufe: mit Shell und apt, läuft als root
FROM dhi.io/python:3.12-debian13-dev AS build
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never
COPY --from=uv /usr/local/bin/uv /usr/local/bin/uv
WORKDIR /srv
COPY requirements.txt .
RUN uv venv --python /usr/bin/python3.12 .venv && uv pip install -r requirements.txt

# ffmpeg fehlt im gehärteten Image: hier installieren und nur Programm und Bibliotheken mitnehmen
FROM dhi.io/python:3.12-debian13-dev AS ffmpeg
# init-system-helpers zuerst: x11-common (über ffmpeg) ruft bei der Einrichtung update-rc.d auf, das im Image fehlt
RUN apt-get update \
    && apt-get install -y --no-install-recommends init-system-helpers \
    && apt-get install -y --no-install-recommends ffmpeg
COPY --from=runtime / /base
COPY collect-ffmpeg.sh /tmp/
RUN sh /tmp/collect-ffmpeg.sh /base /out

FROM runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/srv/.venv/bin:$PATH
WORKDIR /srv
COPY --from=ffmpeg /out/ /
COPY --from=build /srv/.venv ./.venv
COPY main.py split.py ./
EXPOSE 8001
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
