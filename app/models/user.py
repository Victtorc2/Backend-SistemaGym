# app/models/user.py
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from sqlalchemy import Boolean, DateTime, Enum, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base

if TYPE_CHECKING:
    from app.models.asistencia import Asistencia
    from app.models.membresia import Membresia
    from app.models.pago import Pago
    from app.models.venta import Venta

RoleType = Literal["admin", "cliente"]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)

    # DNI — nullable para compatibilidad con usuarios existentes
    # Único cuando se provee (no puede haber dos clientes con el mismo DNI)
    dni: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        unique=True,
        index=True,
        default=None,
        comment="Documento de identidad — permite búsqueda historial de compras",
    )

    role: Mapped[str] = mapped_column(
        Enum("admin", "cliente", name="role_enum"),
        nullable=False, default="cliente", server_default="cliente",
    )
    estado: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Relaciones ────────────────────────────────────────────────────────────
    membresias: Mapped[list["Membresia"]] = relationship(
        "Membresia", back_populates="usuario", cascade="all, delete-orphan", lazy="select"
    )
    pagos: Mapped[list["Pago"]] = relationship(
        "Pago", back_populates="usuario", cascade="all, delete-orphan", lazy="select"
    )
    asistencias: Mapped[list["Asistencia"]] = relationship(
        "Asistencia", back_populates="usuario", cascade="all, delete-orphan", lazy="select"
    )
    ventas: Mapped[list["Venta"]] = relationship(
        "Venta", back_populates="usuario", cascade="all, delete-orphan", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} role={self.role}>"
