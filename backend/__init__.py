"""Backend package — public API."""
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

from backend.config import Settings, get_settings

__all__ = ["Settings", "get_settings"]
