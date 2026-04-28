# app/schemas/asistencia.py
# Contratos de entrada/salida para el módulo de asistencias

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MetodoAsistencia = Literal["qr", "manual"]


# ── Requests ──────────────────────────────────────────────────────────────────

class AsistenciaQRRequest(BaseModel):
    """
    Payload que envía el lector de QR (o la app del cliente).
    Contiene el string crudo que viene del código QR escaneado.
    """
    qr_data: str = Field(
        ...,
        description="String completo del QR escaneado. Formato: GYM::{user_id}::{email}::{firma}",
        examples=["GYM::1::juan@gym.com::a3f9c1d84b0e2f7c9a12"],
    )


class AsistenciaManualRequest(BaseModel):
    """
    Solo admin. Registra una asistencia manualmente sin QR.
    Útil cuando el cliente olvidó el teléfono o el QR no funciona.
    """
    user_id: int = Field(..., gt=0, description="ID del cliente")


# ── Response ──────────────────────────────────────────────────────────────────

class AsistenciaResponse(BaseModel):
    id: int
    user_id: int
    fecha_hora: datetime
    metodo: MetodoAsistencia
    created_at: datetime

    model_config = {"from_attributes": True}


class AccesoResponse(BaseModel):
    """
    Respuesta enriquecida para el lector de QR/manual.
    Incluye el resultado del acceso + datos para mostrar en pantalla del staff.
    """
    acceso_permitido: bool
    motivo: str                              # Mensaje para mostrar en pantalla
    asistencia: AsistenciaResponse | None    # None si se denegó el acceso
    usuario_nombre: str | None = None        # Para mostrar en la pantalla del gym
    membresia_vence: datetime | None = None  # Para informar al staff


class AsistenciaListResponse(BaseModel):
    total: int
    asistencias: list[AsistenciaResponse]
