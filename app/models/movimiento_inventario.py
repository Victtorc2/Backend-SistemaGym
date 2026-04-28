# app/models/movimiento_inventario.py
# Modelo ORM de la tabla `movimientos_inventario`
# Registra TODA operación que cambia el stock — inmutable por diseño.

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.producto import Producto

# ── Constantes de dominio ─────────────────────────────────────────────────────
TIPOS_MOVIMIENTO = ("entrada", "salida")

# Motivos predefinidos — extensibles sin cambiar el Enum
MOTIVOS_ENTRADA = ("compra", "devolucion", "ajuste_positivo", "inicial")
MOTIVOS_SALIDA  = ("venta", "uso_interno", "merma", "ajuste_negativo")
TODOS_MOTIVOS   = MOTIVOS_ENTRADA + MOTIVOS_SALIDA


class MovimientoInventario(Base):
    __tablename__ = "movimientos_inventario"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # FK con índice explícito — se filtra por producto_id con mucha frecuencia
    producto_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("productos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Producto al que pertenece este movimiento",
    )

    tipo: Mapped[str] = mapped_column(
        Enum(*TIPOS_MOVIMIENTO, name="tipo_movimiento_enum"),
        nullable=False,
        comment="'entrada' suma stock, 'salida' lo resta",
    )

    cantidad: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="Unidades movidas (siempre positivo)",
    )

    motivo: Mapped[str] = mapped_column(
        Enum(*TODOS_MOTIVOS, name="motivo_movimiento_enum"),
        nullable=False,
        comment="Razón del movimiento",
    )

    # Referencia externa opcional (número de factura, orden de compra, etc.)
    referencia: Mapped[str | None] = mapped_column(
        String(100), nullable=True, default=None,
        comment="Número de factura, orden o referencia externa (opcional)",
    )

    # Snapshot del stock DESPUÉS del movimiento — facilita auditoría sin recalcular
    stock_resultante: Mapped[int] = mapped_column(
        Integer, nullable=False,
        comment="Stock del producto justo después de este movimiento",
    )

    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,   # filtrado frecuente por fecha
        comment="Cuándo ocurrió el movimiento",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relación ──────────────────────────────────────────────────────────────
    producto: Mapped["Producto"] = relationship(
        "Producto",
        back_populates="movimientos",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Movimiento id={self.id} producto_id={self.producto_id} "
            f"tipo={self.tipo} cantidad={self.cantidad}>"
        )
