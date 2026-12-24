import os


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() == "true"


AUDIO_URL = os.getenv("AUDIO_URL", "http://localhost:8001").rstrip("/")

# Whisper: jeder Server mit OpenAI-kompatiblem /v1/audio/transcriptions (z. B. vLLM, speaches)
WHISPER_BASE_URL = os.getenv("WHISPER_BASE_URL", "http://localhost:8000/v1").rstrip("/")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "openai/whisper-large-v3")
WHISPER_API_KEY = os.getenv("WHISPER_API_KEY", "")
WHISPER_TIMEOUT = float(os.getenv("WHISPER_TIMEOUT", "600"))  # Sekunden je Abschnitt
WHISPER_CHUNK_SECONDS = int(os.getenv("WHISPER_CHUNK_SECONDS", "300"))
# false nur bei selbstsignierten Zertifikaten im eigenen Netz
WHISPER_VERIFY_TLS = os.getenv("WHISPER_VERIFY_TLS", "true").strip().lower() != "false"

# LLM für die Zusammenfassung: OpenAI-kompatibles /v1/chat/completions (Ollama, vLLM, LM Studio …)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gemma4")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0"))
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "600"))
# Größe der Abschnitte, die einzeln kodiert werden, 12000 Zeichen sind gut 10 Minuten (an das Kontextfenster anpassen)
LLM_MAX_CHARS = int(os.getenv("LLM_MAX_CHARS", "12000"))
LLM_JSON_MODE = _flag("LLM_JSON_MODE", "true")
LLM_VERIFY_TLS = os.getenv("LLM_VERIFY_TLS", "true").strip().lower() != "false"

DATA_DIR = os.getenv("DATA_DIR", "./data")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "1000"))

# Langfuse-Tracing (optional; aktiv, sobald Public und Secret Key gesetzt sind)
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_BASE_URL = os.getenv("LANGFUSE_BASE_URL", "http://localhost:3000")
LANGFUSE_ENVIRONMENT = os.getenv("LANGFUSE_ENVIRONMENT", "default")
# Anders als bei quackflow standardmäßig aus: Gesprächsinhalte gehen nur auf ausdrücklichen Wunsch an Langfuse
LANGFUSE_LOG_CONTENT = _flag("LANGFUSE_LOG_CONTENT", "false")
TRACING_ENABLED = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY)
