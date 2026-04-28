# app/models/pago.py
# Modelo ORM de la tabla `pagos`

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    # Solo para type checkers — SQLAlchemy usa strings en runtime
    from app.models.membresia import Membresia
    from app.models.user import User


# ── Constantes de dominio ─────────────────────────────────────────────────────
METODOS_PAGO = ("efectivo", "yape", "plin", "transferencia", "tarjeta")


class Pago(Base):
    __tablename__ = "pagos"

    # ── Columnas ──────────────────────────────────────────────────────────────
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Usuario que realizó el pago",
    )

    membresia_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("membresias.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Membresía que cubre este pago",
    )

    monto: Mapped[float] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Importe pagado",
    )

    metodo: Mapped[str] = mapped_column(
        Enum(*METODOS_PAGO, name="metodo_pago_enum"),
        nullable=False,
        comment="Canal de pago utilizado",
    )

    # Fecha en que ocurrió el pago (puede diferir de created_at si se carga retroactivo)
    fecha: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Fecha/hora en que se realizó el pago",
    )

    # Nota o referencia libre (número de operación, recibo, etc.)
    referencia: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        default=None,
        comment="Número de operación o referencia externa (opcional)",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relaciones (strings diferidos → sin import circular) ──────────────────
    usuario: Mapped["User"] = relationship(
        "User",
        back_populates="pagos",
        lazy="select",
    )

    membresia: Mapped["Membresia"] = relationship(
        "Membresia",
        back_populates="pagos",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Pago id={self.id} user_id={self.user_id} "
            f"membresia_id={self.membresia_id} monto={self.monto}>"
        )
