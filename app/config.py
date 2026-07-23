import os

PORTAL_BASE_URL: str = os.getenv("PORTAL_BASE_URL", "https://urja-ops.flockenergy.tech")
PORTAL_EMAIL: str = os.getenv("PORTAL_EMAIL", "operator@urja.local")
PORTAL_PASSWORD: str = os.getenv("PORTAL_PASSWORD", "urja-ops-2026")
HTTP_TIMEOUT: float = float(os.getenv("HTTP_TIMEOUT", "15.0"))
CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))

API_TITLE: str = "Urja Meter Ops API"
API_VERSION: str = "1.0.0"
API_DESCRIPTION: str = "REST API proxy over legacy Urja portal"

HOST: str = os.getenv("HOST", "0.0.0.0")
PORT: int = int(os.getenv("PORT", "8000"))
