# app/models/detalle_venta.py
# Modelo ORM de la tabla `detalles_venta`
# Captura precio_unitario en el momento de la venta — inmutable por diseño.

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.producto import Producto
    from app.models.venta import Venta


class DetalleVenta(Base):
    __tablename__ = "detalles_venta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    venta_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("ventas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Venta a la que pertenece este ítem",
    )
    producto_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("productos.id", ondelete="RESTRICT"),   # no borrar producto con ventas
        nullable=False,
        index=True,
        comment="Producto vendido",
    )

    cantidad: Mapped[int] = mapped_column(Integer, nullable=False)

    # Snapshot del precio al momento de la venta — no cambia si el producto se actualiza
    precio_unitario: Mapped[float] = mapped_column(
        Numeric(10, 2), nullable=False,
        comment="Precio capturado al momento de la venta",
    )
    subtotal: Mapped[float] = mapped_column(
        Numeric(10, 2), nullable=False,
        comment="precio_unitario * cantidad",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relaciones ────────────────────────────────────────────────────────────
    venta: Mapped["Venta"] = relationship("Venta", back_populates="detalles", lazy="select")
    producto: Mapped["Producto"] = relationship("Producto", lazy="select")

    def __repr__(self) -> str:
        return (
            f"<DetalleVenta id={self.id} venta_id={self.venta_id} "
            f"producto_id={self.producto_id} cantidad={self.cantidad}>"
        )
