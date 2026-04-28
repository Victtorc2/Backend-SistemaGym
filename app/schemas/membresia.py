# app/schemas/membresia.py
# Contratos de entrada/salida para membresías

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Tipos literales que reflejan exactamente los Enum del modelo
TipoMembresia = Literal["mensual", "trimestral", "semestral", "anual"]
EstadoMembresia = Literal["activa", "vencida", "cancelada"]


# ── CREATE ────────────────────────────────────────────────────────────────────

class MembresiaCreate(BaseModel):
    user_id: int = Field(..., gt=0, description="ID del usuario al que se asigna")
    tipo: TipoMembresia
    precio: float = Field(..., gt=0, description="Precio en moneda local")
    fecha_inicio: datetime = Field(..., description="Inicio de vigencia (ISO 8601)")
    fecha_fin: datetime | None = Field(
        default=None,
        description="Fin de vigencia. Si se omite, se calcula automáticamente según el tipo.",
    )

    @field_validator("precio")
    @classmethod
    def precio_con_dos_decimales(cls, v: float) -> float:
        return round(v, 2)

    @model_validator(mode="after")
    def validar_fechas(self) -> "MembresiaCreate":
        """
        Si fecha_fin fue proporcionada, verifica que sea posterior a fecha_inicio.
        Si no fue proporcionada, se calcula en el servicio.
        """
        if self.fecha_fin is not None and self.fecha_fin <= self.fecha_inicio:
            raise ValueError("fecha_fin debe ser posterior a fecha_inicio")
        return self

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": 1,
                    "tipo": "mensual",
                    "precio": 50.00,
                    "fecha_inicio": "2025-01-01T00:00:00Z",
                }
            ]
        }
    }


# ── UPDATE ────────────────────────────────────────────────────────────────────

class MembresiaUpdate(BaseModel):
    """
    Todos los campos son opcionales — PATCH semántico.
    Solo se actualiza lo que se envía.
    """
    tipo: TipoMembresia | None = None
    precio: float | None = Field(default=None, gt=0)
    fecha_inicio: datetime | None = None
    fecha_fin: datetime | None = None
    estado: EstadoMembresia | None = None

    @field_validator("precio")
    @classmethod
    def precio_con_dos_decimales(cls, v: float | None) -> float | None:
        return round(v, 2) if v is not None else None

    @model_validator(mode="after")
    def validar_fechas_si_presentes(self) -> "MembresiaUpdate":
        if (
            self.fecha_inicio is not None
            and self.fecha_fin is not None
            and self.fecha_fin <= self.fecha_inicio
        ):
            raise ValueError("fecha_fin debe ser posterior a fecha_inicio")
        return self


# ── RESPONSE ──────────────────────────────────────────────────────────────────

class MembresiaResponse(BaseModel):
    id: int
    user_id: int
    tipo: TipoMembresia
    precio: float
    fecha_inicio: datetime
    fecha_fin: datetime
    estado: EstadoMembresia
    created_at: datetime
    # Campo calculado: días restantes (puede ser negativo si vencida)
    dias_restantes: int | None = None

    model_config = {"from_attributes": True}


class MembresiaListResponse(BaseModel):
    """Wrapper para listar membresías con resumen."""
    total: int
    activa: MembresiaResponse | None
    historial: list[MembresiaResponse]
