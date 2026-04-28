# app/models/venta.py
# Modelo ORM de la tabla `ventas`
# Soporta clientes del gym (user_id) y clientes externos (nombre + dni)

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.detalle_venta import DetalleVenta
    from app.models.user import User

METODOS_PAGO_VENTA = ("tarjeta", "yape", "plin", "efectivo")


class Venta(Base):
    __tablename__ = "ventas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # ── Cliente: gym member (opcional) ───────────────────────────────────────
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        default=None,
        comment="ID del cliente del gym. NULL si es cliente externo.",
    )

    # ── Cliente: externo (opcional cuando user_id está presente) ─────────────
    cliente_nombre: Mapped[str | None] = mapped_column(
        String(150), nullable=True, default=None,
        comment="Nombre del cliente externo"
    )
    cliente_dni: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        default=None,
        index=True,           # índice para búsquedas por DNI
        comment="DNI del cliente externo o del gym member — facilita historial",
    )

    # ── Venta ────────────────────────────────────────────────────────────────
    total: Mapped[float] = mapped_column(
        Numeric(10, 2), nullable=False,
        comment="Suma de todos los subtotales",
    )
    metodo_pago: Mapped[str] = mapped_column(
        Enum(*METODOS_PAGO_VENTA, name="metodo_pago_venta_enum"),
        nullable=False,
    )
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relaciones ────────────────────────────────────────────────────────────
    usuario: Mapped["User | None"] = relationship(
        "User", back_populates="ventas", lazy="select"
    )
    detalles: Mapped[list["DetalleVenta"]] = relationship(
        "DetalleVenta",
        back_populates="venta",
        cascade="all, delete-orphan",
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<Venta id={self.id} total={self.total} metodo={self.metodo_pago}>"
