# app/schemas/producto.py
# Contratos Pydantic para el modelo Producto

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


EstadoProducto = Literal["activo", "inactivo"]


# ── CREATE ────────────────────────────────────────────────────────────────────

class ProductoCreate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=150, examples=["Whey Protein Gold"])
    marca: str = Field(..., min_length=1, max_length=100, examples=["ON Nutrition"])
    descripcion: str | None = Field(default=None, max_length=1000)
    precio: float = Field(..., gt=0, description="Precio de venta unitario")
    stock: int = Field(default=0, ge=0, description="Stock inicial")
    stock_minimo: int = Field(
        default=5, ge=0,
        description="Se mostrará alerta cuando stock <= este valor",
    )

    @field_validator("precio")
    @classmethod
    def precio_redondear(cls, v: float) -> float:
        return round(v, 2)

    @field_validator("nombre", "marca")
    @classmethod
    def strip_strings(cls, v: str) -> str:
        return v.strip()

    model_config = {
        "json_schema_extra": {
            "examples": [{
                "nombre": "Whey Protein Gold Standard",
                "marca": "Optimum Nutrition",
                "descripcion": "Proteína de suero de leche, sabor vainilla, 2lb",
                "precio": 89.90,
                "stock": 20,
                "stock_minimo": 5,
            }]
        }
    }


# ── UPDATE ────────────────────────────────────────────────────────────────────

class ProductoUpdate(BaseModel):
    """PATCH semántico — solo actualiza los campos enviados."""
    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    marca: str | None = Field(default=None, min_length=1, max_length=100)
    descripcion: str | None = None
    precio: float | None = Field(default=None, gt=0)
    stock_minimo: int | None = Field(default=None, ge=0)
    estado: bool | None = None

    @field_validator("precio")
    @classmethod
    def precio_redondear(cls, v: float | None) -> float | None:
        return round(v, 2) if v is not None else None


# ── RESPONSE ──────────────────────────────────────────────────────────────────

class ProductoResponse(BaseModel):
    id: int
    nombre: str
    marca: str
    descripcion: str | None
    precio: float
    stock: int
    stock_minimo: int
    estado: bool
    stock_bajo: bool       # Campo calculado — alerta visual para el frontend
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductoListResponse(BaseModel):
    total: int
    productos: list[ProductoResponse]
    con_stock_bajo: int    # Cuántos productos necesitan reposición
