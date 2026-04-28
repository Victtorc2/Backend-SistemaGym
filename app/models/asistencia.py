# app/models/asistencia.py
# Modelo ORM de la tabla `asistencias`

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.user import User

# Métodos de registro de asistencia
METODOS_ASISTENCIA = ("qr", "manual")


class Asistencia(Base):
    __tablename__ = "asistencias"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Cliente que registró la asistencia",
    )

    fecha_hora: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Momento exacto del acceso",
    )

    metodo: Mapped[str] = mapped_column(
        Enum(*METODOS_ASISTENCIA, name="metodo_asistencia_enum"),
        nullable=False,
        comment="'qr' = escaneó su QR, 'manual' = registrado por admin",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relación (string diferido → sin import circular) ──────────────────────
    usuario: Mapped["User"] = relationship(
        "User",
        back_populates="asistencias",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<Asistencia id={self.id} user_id={self.user_id} "
            f"metodo={self.metodo} fecha_hora={self.fecha_hora}>"
        )
