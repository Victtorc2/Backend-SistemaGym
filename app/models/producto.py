# app/models/producto.py
# Modelo ORM de la tabla `productos`

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.movimiento_inventario import MovimientoInventario


class Producto(Base):
    __tablename__ = "productos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    nombre: Mapped[str] = mapped_column(
        String(150), nullable=False, index=True,
        comment="Nombre del suplemento/producto"
    )
    marca: Mapped[str] = mapped_column(
        String(100), nullable=False,
        comment="Marca del fabricante"
    )
    descripcion: Mapped[str | None] = mapped_column(
        Text, nullable=True, default=None,
        comment="Descripción opcional del producto"
    )

    # DECIMAL(10,2) — nunca float nativo para dinero
    precio: Mapped[float] = mapped_column(
        Numeric(10, 2), nullable=False,
        comment="Precio de venta unitario"
    )

    stock: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0",
        comment="Unidades disponibles actualmente"
    )
    stock_minimo: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default="5",
        comment="Alerta cuando stock <= este valor"
    )

    estado: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1",
        comment="True = activo, False = desactivado (baja lógica)"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relación ──────────────────────────────────────────────────────────────
    movimientos: Mapped[list["MovimientoInventario"]] = relationship(
        "MovimientoInventario",
        back_populates="producto",
        cascade="all, delete-orphan",
        lazy="select",
        order_by="MovimientoInventario.fecha.desc()",
    )

    # ── Propiedad calculada (sin columna extra en BD) ─────────────────────────
    @property
    def stock_bajo(self) -> bool:
        """True si el stock actual está en o por debajo del mínimo configurado."""
        return self.stock <= self.stock_minimo

    def __repr__(self) -> str:
        return f"<Producto id={self.id} nombre={self.nombre!r} stock={self.stock}>"
