# app/schemas/venta.py
# Contratos Pydantic para el módulo de ventas

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MetodoPagoVenta = Literal["tarjeta", "yape", "plin", "efectivo"]


# ── Items dentro del request de creación ────────────────────────────────────

class ItemVentaRequest(BaseModel):
    producto_id: int = Field(..., gt=0)
    cantidad: int = Field(..., gt=0, description="Unidades a comprar")


# ── CREATE ────────────────────────────────────────────────────────────────────

class VentaCreate(BaseModel):
    """
    Regla de cliente — debe cumplirse exactamente uno de:
    - user_id (cliente del gym)
    - cliente_nombre + cliente_dni (cliente externo)
    """
    user_id: int | None = Field(
        default=None, gt=0,
        description="ID del cliente registrado en el gym. Mutualmente exclusivo con cliente_nombre/dni.",
    )
    cliente_nombre: str | None = Field(
        default=None, max_length=150,
        description="Nombre del cliente externo. Requerido si no hay user_id.",
    )
    cliente_dni: str | None = Field(
        default=None, max_length=20,
        description="DNI del cliente externo. Requerido si no hay user_id.",
        examples=["12345678"],
    )
    metodo_pago: MetodoPagoVenta
    items: list[ItemVentaRequest] = Field(..., min_length=1, description="Mínimo 1 producto")

    @field_validator("cliente_nombre")
    @classmethod
    def strip_nombre(cls, v: str | None) -> str | None:
        return v.strip() if v else None

    @field_validator("cliente_dni")
    @classmethod
    def strip_dni(cls, v: str | None) -> str | None:
        return v.strip() if v else None

    @model_validator(mode="after")
    def validar_cliente(self) -> "VentaCreate":
        """
        Exactamente una de las dos opciones debe estar completa:
        - user_id está presente, O
        - cliente_nombre Y cliente_dni están presentes
        """
        tiene_user = self.user_id is not None
        tiene_externo = self.cliente_nombre and self.cliente_dni

        if not tiene_user and not tiene_externo:
            raise ValueError(
                "Debe proveer 'user_id' (cliente del gym) "
                "o 'cliente_nombre' + 'cliente_dni' (cliente externo)."
            )
        if tiene_user and (self.cliente_nombre or self.cliente_dni):
            raise ValueError(
                "No puede proveer 'user_id' junto con 'cliente_nombre'/'cliente_dni'. "
                "Use uno u otro."
            )
        # Verificar productos sin duplicados en la lista
        ids = [i.producto_id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("La lista de items contiene productos duplicados.")
        return self

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "description": "Venta a cliente del gym",
                    "value": {
                        "user_id": 1,
                        "metodo_pago": "yape",
                        "items": [{"producto_id": 1, "cantidad": 2}],
                    }
                },
                {
                    "description": "Venta a cliente externo",
                    "value": {
                        "cliente_nombre": "Pedro Quispe",
                        "cliente_dni": "87654321",
                        "metodo_pago": "efectivo",
                        "items": [
                            {"producto_id": 1, "cantidad": 1},
                            {"producto_id": 2, "cantidad": 3},
                        ],
                    }
                },
            ]
        }
    }


# ── RESPONSES ─────────────────────────────────────────────────────────────────

class DetalleVentaResponse(BaseModel):
    id: int
    producto_id: int
    producto_nombre: str           # desnormalizado para evitar N+1
    cantidad: int
    precio_unitario: float
    subtotal: float

    model_config = {"from_attributes": False}


class VentaResponse(BaseModel):
    id: int
    # Cliente — uno de los dos grupos estará relleno
    user_id: int | None
    cliente_nombre: str | None     # nombre real si gym member, provisto si externo
    cliente_dni: str | None
    # Venta
    total: float
    metodo_pago: MetodoPagoVenta
    fecha: datetime
    created_at: datetime
    # Detalles embebidos (evita N+1 en listado)
    detalles: list[DetalleVentaResponse] = []

    model_config = {"from_attributes": False}


class VentaListResponse(BaseModel):
    total: int
    ventas: list[VentaResponse]


class HistorialDNIResponse(BaseModel):
    """Resultado de GET /ventas/dni/{dni}"""
    dni: str
    cliente_nombre: str | None     # nombre encontrado (puede venir de users.nombre)
    total_compras: int
    total_gastado: float
    ventas: list[VentaResponse]


class ClienteBusquedaResponse(BaseModel):
    """Resultado de GET /clientes/search?dni=XXXX"""
    encontrado: bool
    es_miembro_gym: bool
    user_id: int | None
    nombre: str | None
    dni: str | None
    email: str | None
