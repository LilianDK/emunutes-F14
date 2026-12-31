"""Verbindung zu einem OpenAI-kompatiblen Server. Whisper und LLM nutzen dieselbe Prüfung und dieselben Fehlertexte."""
from dataclasses import dataclass

import httpx

import api_key
import config

CONNECT_TIMEOUT = 10   # Sekunden; die Antwort selbst darf viel länger dauern


@dataclass(frozen=True)
class Connection:
    """Ausschließlich aus der .env bzw. den Umgebungsvariablen (im Cluster: ConfigMap/Secret)."""
    label: str          # Name in Meldungen
    prefix: str         # Anfang der Umgebungsvariablen: WHISPER oder LLM
    base_url: str  # Adresse des Servers
    model: str  # Name des Modells
    api_key: str = ""  # Schlüssel für den Zugang, leer = ohne
    verify_tls: bool = True  # Zertifikat des Servers prüfen

    def headers(self) -> dict:
        return api_key.headers(self.api_key, f"{self.prefix}_API_KEY")

    def client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=min(timeout, CONNECT_TIMEOUT)), verify=self.verify_tls)

    @property
    def certificate_hint(self) -> str:
        return ("Das Zertifikat des Servers wird nicht anerkannt. Am besten das interne Zertifikat einbinden (SSL_CERT_FILE), "
                f"sonst im eigenen Netz {self.prefix}_VERIFY_TLS=false setzen (im Chart {self.prefix.lower()}.verifyTls)")

    def access_denied(self) -> str:
        return api_key.describe(self.api_key, f"{self.prefix}_API_KEY")


def whisper() -> Connection:
    return Connection("Whisper", "WHISPER", config.WHISPER_BASE_URL, config.WHISPER_MODEL, config.WHISPER_API_KEY,
                      config.WHISPER_VERIFY_TLS)


def llm() -> Connection:
    return Connection("LLM", "LLM", config.LLM_BASE_URL, config.LLM_MODEL, config.LLM_API_KEY, config.LLM_VERIFY_TLS)


def _is_certificate_error(exc: Exception) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(exc)


async def check(c: Connection) -> dict:
    """Ist der Server erreichbar und kennt er das Modell? status: "ok", "model_missing" oder ein Fehlertext."""
    result = {"model": c.model, "base_url": c.base_url}
    try:
        async with c.client(5) as client:
            r = await client.get(f"{c.base_url}/models", headers=c.headers())
    except api_key.ApiKeyError as exc:
        return {**result, "status": f"nicht nutzbar ({exc})"}
    except httpx.HTTPError as exc:
        reason = c.certificate_hint if _is_certificate_error(exc) else exc.__class__.__name__
        return {**result, "status": f"nicht erreichbar ({reason})"}
    if r.status_code in (401, 403):
        return {**result, "status": f"lehnt den Zugriff ab ({r.status_code}). {c.access_denied()}".rstrip(".")}
    if r.status_code != 200:
        return {**result, "status": f"Fehler {r.status_code}"}
    try:
        models = [m.get("id") for m in r.json().get("data", []) if m.get("id")]
    except (ValueError, AttributeError):
        return {**result, "status": "Antwort ist keine OpenAI-kompatible Modellliste"}
    known = {c.model, f"{c.model}:latest"} & set(models)  # Ollama: "gemma4" entspricht "gemma4:latest"
    return {**result, "status": "ok" if known else "model_missing", "models": models}


def error_text(exc: Exception, c: Connection) -> str:
    """Fehler beim Aufruf in einen lesbaren Satz übersetzen."""
    if isinstance(exc, api_key.ApiKeyError):
        return f"{c.label}-Fehler: {exc}"
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        text = api_key.redact(_detail(exc.response), c.api_key)
        if status in (401, 403):
            return f"{c.label}-Fehler {status}: {text.rstrip('.')}. {c.access_denied()}"
        if status == 413:
            return f"{c.label}-Fehler 413: Der Abschnitt ist dem Server zu groß. WHISPER_CHUNK_SECONDS verkleinern."
        return f"{c.label}-Fehler {status}: {text}"
    if isinstance(exc, httpx.ConnectTimeout):
        return f"{c.label} nicht erreichbar: keine Verbindung innerhalb von {CONNECT_TIMEOUT} Sekunden. {c.prefix}_BASE_URL und Netzwerk prüfen."
    if isinstance(exc, httpx.TimeoutException):
        return f"{c.label} hat nicht rechtzeitig geantwortet ({c.prefix}_TIMEOUT erhöhen oder kleineres Modell nutzen)."
    if isinstance(exc, httpx.HTTPError):
        return f"{c.label} nicht erreichbar: {c.certificate_hint if _is_certificate_error(exc) else exc}"
    return f"{c.label}: Antwort nicht verwendbar ({exc})"


def _detail(response: httpx.Response) -> str:
    """Fehlertext aus den üblichen Formaten (OpenAI/Ollama: error, FastAPI: detail)."""
    try:
        body = response.json()
        detail = body.get("error") or body.get("detail") or body.get("message")
        if isinstance(detail, dict):
            detail = detail.get("message")
    except (ValueError, AttributeError):
        detail = None
    return str(detail or response.text)[:300]
