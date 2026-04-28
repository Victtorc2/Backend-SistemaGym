# app/schemas/pago.py
# Contratos de entrada/salida para el módulo de pagos

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.membresia import MembresiaResponse

# Tipos literales que espeja exactamente el Enum del modelo
MetodoPago = Literal["efectivo", "yape", "plin", "transferencia", "tarjeta"]


# ── CREATE ────────────────────────────────────────────────────────────────────

class PagoCreate(BaseModel):
    user_id: int = Field(..., gt=0, description="ID del usuario que paga")
    membresia_id: int = Field(..., gt=0, description="ID de la membresía a cubrir")
    monto: float = Field(..., gt=0, description="Importe del pago (debe ser > 0)")
    metodo: MetodoPago = Field(..., description="Canal de pago utilizado")
    fecha: datetime | None = Field(
        default=None,
        description="Fecha del pago. Si se omite, se usa la hora actual UTC.",
    )
    referencia: str | None = Field(
        default=None,
        max_length=100,
        description="Número de operación, recibo o referencia externa (opcional)",
        examples=["OP-20250115-001"],
    )

    @field_validator("monto")
    @classmethod
    def monto_con_dos_decimales(cls, v: float) -> float:
        return round(v, 2)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": 1,
                    "membresia_id": 1,
                    "monto": 50.00,
                    "metodo": "yape",
                    "referencia": "OP-20250115-001",
                }
            ]
        }
    }


# ── RESPONSE ──────────────────────────────────────────────────────────────────

class PagoResponse(BaseModel):
    id: int
    user_id: int
    membresia_id: int
    monto: float
    metodo: MetodoPago
    fecha: datetime
    referencia: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class PagoConMembresiaResponse(BaseModel):
    """
    Respuesta enriquecida al registrar un pago:
    incluye el pago y el estado actualizado de la membresía.
    """
    pago: PagoResponse
    membresia_actualizada: MembresiaResponse
    accion_membresia: Literal["reactivada", "extendida"]
    mensaje: str


class PagoListResponse(BaseModel):
    total: int
    pagos: list[PagoResponse]
