# app/schemas/movimiento.py
# Contratos Pydantic para MovimientoInventario

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Tipos literales que reflejan los Enum del modelo
TipoMovimiento = Literal["entrada", "salida"]
MotivoEntrada  = Literal["compra", "devolucion", "ajuste_positivo", "inicial"]
MotivoSalida   = Literal["venta", "uso_interno", "merma", "ajuste_negativo"]


# ── ENTRADA ───────────────────────────────────────────────────────────────────

class EntradaInventarioRequest(BaseModel):
    """Registra un ingreso de mercancía al stock."""
    producto_id: int = Field(..., gt=0)
    cantidad: int = Field(..., gt=0, description="Unidades que ingresan")
    motivo: MotivoEntrada = Field(default="compra")
    referencia: str | None = Field(
        default=None,
        max_length=100,
        description="Número de factura o referencia de la compra",
        examples=["FAC-2025-001"],
    )

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "producto_id": 1,
                "cantidad": 50,
                "motivo": "compra",
                "referencia": "FAC-2025-001",
            }]
        }
    }


# ── SALIDA ────────────────────────────────────────────────────────────────────

class SalidaInventarioRequest(BaseModel):
    """Registra una salida de stock (no venta — para ventas usar /ventas)."""
    producto_id: int = Field(..., gt=0)
    cantidad: int = Field(..., gt=0, description="Unidades que salen")
    motivo: MotivoSalida = Field(default="ajuste_negativo")
    referencia: str | None = Field(
        default=None,
        max_length=100,
        description="Referencia interna opcional",
    )


# ── INTERNAL (para reutilización en VentasService) ────────────────────────────

class _DescuentoStockInterno(BaseModel):
    """
    Schema interno para descontar stock desde el módulo de ventas.
    No se expone como endpoint — solo se usa en service-to-service.
    """
    producto_id: int
    cantidad: int
    referencia: str | None = None   # ID de venta como referencia


# ── RESPONSE ──────────────────────────────────────────────────────────────────

class MovimientoResponse(BaseModel):
    id: int
    producto_id: int
    tipo: TipoMovimiento
    cantidad: int
    motivo: str
    referencia: str | None
    stock_resultante: int     # Snapshot del stock tras el movimiento
    fecha: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class MovimientoListResponse(BaseModel):
    total: int
    movimientos: list[MovimientoResponse]


class OperacionInventarioResponse(BaseModel):
    """Respuesta enriquecida al registrar entrada o salida."""
    movimiento: MovimientoResponse
    producto_nombre: str
    stock_anterior: int
    stock_actual: int
    alerta_stock_bajo: bool
    mensaje: str
