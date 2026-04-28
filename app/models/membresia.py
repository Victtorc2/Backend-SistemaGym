# app/models/membresia.py
# Modelo ORM de la tabla `membresias`

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.pago import Pago
    from app.models.user import User


# ── Constantes de dominio ─────────────────────────────────────────────────────
TIPOS_VALIDOS = ("mensual", "trimestral", "semestral", "anual")
ESTADOS_VALIDOS = ("activa", "vencida", "cancelada")

# Días que dura cada tipo de membresía — se usa también en pago_service
DURACION_DIAS: dict[str, int] = {
    "mensual": 30,
    "trimestral": 90,
    "semestral": 180,
    "anual": 365,
}


class Membresia(Base):
    __tablename__ = "membresias"

    # ── Columnas ──────────────────────────────────────────────────────────────
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    tipo: Mapped[str] = mapped_column(
        Enum(*TIPOS_VALIDOS, name="tipo_membresia_enum"),
        nullable=False,
    )

    precio: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)

    fecha_inicio: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    fecha_fin: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    estado: Mapped[str] = mapped_column(
        Enum(*ESTADOS_VALIDOS, name="estado_membresia_enum"),
        nullable=False,
        default="activa",
        server_default="activa",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relaciones ────────────────────────────────────────────────────────────
    usuario: Mapped["User"] = relationship(
        "User",
        back_populates="membresias",
        lazy="select",
    )

    pagos: Mapped[list["Pago"]] = relationship(
        "Pago",
        back_populates="membresia",
        cascade="all, delete-orphan",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Membresia id={self.id} user_id={self.user_id} "
            f"tipo={self.tipo} estado={self.estado}>"
        )
