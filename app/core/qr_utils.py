# app/core/qr_utils.py
# Lógica de generación y verificación de QR — compartida entre panel y asistencias
#
# Formato del QR:  GYM::{user_id}::{email}::{firma_hmac_24hex}
# La firma HMAC-SHA256 vincula user_id + email con SECRET_KEY del servidor.
# Cualquier módulo que necesite generar o verificar QRs importa desde aquí.

import hashlib
import hmac
import json

from app.core.config import settings

# ── Prefijo obligatorio — rechazar QRs de otros sistemas ─────────────────────
QR_PREFIX = "GYM"
QR_SEPARATOR = "::"
QR_PARTS = 4   # GYM :: user_id :: email :: firma


# ── Generación ────────────────────────────────────────────────────────────────

def generar_firma(user_id: int, email: str) -> str:
    """
    HMAC-SHA256 truncado (24 hex chars = 96 bits).
    Determinista: mismos inputs → misma firma siempre.
    """
    payload = json.dumps({"uid": user_id, "email": email}, sort_keys=True)
    return hmac.new(
        settings.SECRET_KEY.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()[:24]


def construir_qr_data(user_id: int, email: str) -> str:
    """Construye el string que se codifica dentro del QR PNG."""
    firma = generar_firma(user_id, email)
    return f"{QR_PREFIX}{QR_SEPARATOR}{user_id}{QR_SEPARATOR}{email}{QR_SEPARATOR}{firma}"


# ── Verificación ──────────────────────────────────────────────────────────────

class QRInvalidoError(ValueError):
    """Lanzada cuando el string QR no pasa la verificación."""
    pass


def verificar_y_parsear_qr(qr_data: str) -> tuple[int, str]:
    """
    Verifica la firma HMAC del QR y extrae (user_id, email).

    Lanza QRInvalidoError con mensaje descriptivo en caso de:
    - Formato incorrecto (no tiene 4 partes separadas por '::')
    - Prefijo no es 'GYM'
    - user_id no es un entero
    - Firma HMAC no coincide (QR manipulado o de otro sistema)

    Retorna:
        (user_id: int, email: str)
    """
    partes = qr_data.strip().split(QR_SEPARATOR)

    if len(partes) != QR_PARTS:
        raise QRInvalidoError(
            f"Formato de QR inválido. Se esperan {QR_PARTS} partes separadas por '::'."
        )

    prefijo, raw_user_id, email, firma_recibida = partes

    if prefijo != QR_PREFIX:
        raise QRInvalidoError(f"QR no pertenece a este sistema (prefijo '{prefijo}' desconocido).")

    try:
        user_id = int(raw_user_id)
    except ValueError:
        raise QRInvalidoError(f"user_id '{raw_user_id}' no es un entero válido.")

    # ── Verificación criptográfica con comparación en tiempo constante ────────
    firma_esperada = generar_firma(user_id, email)
    if not hmac.compare_digest(firma_recibida, firma_esperada):
        raise QRInvalidoError("Firma del QR inválida. El código fue manipulado o es de otro sistema.")

    return user_id, email
