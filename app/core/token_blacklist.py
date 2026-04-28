# app/core/token_blacklist.py
# Blacklist de tokens para logout — en memoria por defecto
#
# ⚠️  EN PRODUCCIÓN: reemplazar TokenBlacklist por una implementación Redis:
#     - Los tokens persisten entre reinicios del servidor
#     - Funciona en entornos multi-worker (Gunicorn/Uvicorn workers)
#     - TTL automático igual al tiempo de expiración del token
#
# La interfaz (add / contains) es idéntica → el cambio es transparente.

import threading
from datetime import datetime, timezone


class _InMemoryBlacklist:
    """
    Almacena tokens revocados en memoria junto a su fecha de expiración.
    Un hilo de limpieza periódica evita que el set crezca indefinidamente.

    Thread-safe: usa un lock para operaciones concurrentes en multi-threading.
    """

    def __init__(self) -> None:
        self._store: dict[str, datetime] = {}   # token_jti → expira_en
        self._lock = threading.Lock()

    def add(self, jti: str, expires_at: datetime) -> None:
        """Marca el token como revocado hasta su fecha de expiración natural."""
        with self._lock:
            self._store[jti] = expires_at
            self._cleanup()

    def contains(self, jti: str) -> bool:
        """Retorna True si el token está en la blacklist y aún no expiró."""
        with self._lock:
            if jti not in self._store:
                return False
            if datetime.now(timezone.utc) > self._store[jti]:
                del self._store[jti]    # Expirado → limpiar
                return False
            return True

    def _cleanup(self) -> None:
        """Elimina entradas expiradas (llamado desde add, bajo lock)."""
        ahora = datetime.now(timezone.utc)
        self._store = {
            jti: exp
            for jti, exp in self._store.items()
            if exp > ahora
        }


# ── Instancia global ──────────────────────────────────────────────────────────
# Importar desde aquí en dependencies.py y auth_service.py
token_blacklist = _InMemoryBlacklist()
