# app/schemas/panel.py
# Schemas del panel de autoservicio del cliente
# Principio: componer desde schemas existentes, no duplicar campos

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr

from app.schemas.membresia import MembresiaResponse
from app.schemas.pago import PagoResponse


# ── Perfil ────────────────────────────────────────────────────────────────────

class PerfilResponse(BaseModel):
    """Vista del perfil del cliente autenticado."""
    id: int
    nombre: str
    email: EmailStr
    role: Literal["admin", "cliente"]
    estado: bool
    miembro_desde: datetime     # alias legible de User.created_at


# ── Estado de membresía (vista cliente) ───────────────────────────────────────

class EstadoMembresiaCliente(BaseModel):
    """
    Vista enriquecida de membresía para el cliente.
    Incluye indicador de acceso y mensaje UI-ready.
    """
    tiene_membresia: bool
    acceso_permitido: bool          # True solo si estado == "activa"
    membresia: MembresiaResponse | None = None
    mensaje: str                    # Texto de estado para mostrar en la app


# ── QR de acceso ──────────────────────────────────────────────────────────────

class QRResponse(BaseModel):
    """Código QR de identificación del cliente."""
    user_id: int
    qr_data: str                    # Texto codificado en el QR (verificable)
    qr_base64: str                  # PNG en base64 → usar en <img src="data:image/png;base64,..." />
    generado_en: datetime
    instrucciones: str = (
        "Muestra este código al ingresar al gimnasio. "
        "El personal lo escaneará para verificar tu acceso."
    )


# ── Dashboard completo ────────────────────────────────────────────────────────

class DashboardResponse(BaseModel):
    """
    Toda la información del cliente en una sola respuesta.
    Ideal para la pantalla principal de la app móvil (1 request = todo).
    """
    perfil: PerfilResponse
    membresia: EstadoMembresiaCliente
    ultimos_pagos: list[PagoResponse]   # Últimos 5 pagos
    total_pagos: int
