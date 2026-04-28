# app/services/panel_service.py
# Orquesta servicios existentes — sin duplicar lógica de negocio

import base64
import io
from datetime import datetime, timezone

import qrcode
import qrcode.constants
from sqlalchemy.orm import Session

from app.core.qr_utils import construir_qr_data   # ← ahora centralizado
from app.models.membresia import Membresia
from app.models.pago import Pago
from app.models.user import User
from app.schemas.membresia import MembresiaResponse
from app.schemas.panel import (
    DashboardResponse,
    EstadoMembresiaCliente,
    PerfilResponse,
    QRResponse,
)
from app.schemas.pago import PagoResponse
from app.services.membresia_service import (
    _membresia_to_response,  # noqa: PLC2701
    _sincronizar_estado,     # noqa: PLC2701
)


def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _user_a_perfil(user: User) -> PerfilResponse:
    return PerfilResponse(
        id=user.id,
        nombre=user.nombre,
        email=user.email,
        role=user.role,
        estado=user.estado,
        miembro_desde=user.created_at,
    )


def _qr_a_base64(qr_data: str) -> str:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(qr_data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return base64.b64encode(buf.read()).decode()


class PanelService:

    @staticmethod
    def obtener_perfil(user: User) -> PerfilResponse:
        return _user_a_perfil(user)

    @staticmethod
    def obtener_membresia(user: User, db: Session) -> EstadoMembresiaCliente:
        membresia: Membresia | None = (
            db.query(Membresia)
            .filter(Membresia.user_id == user.id)
            .order_by(Membresia.created_at.desc())
            .first()
        )

        if membresia is None:
            return EstadoMembresiaCliente(
                tiene_membresia=False,
                acceso_permitido=False,
                mensaje="No tienes membresía registrada. Contacta a recepción.",
            )

        estado_previo = membresia.estado
        _sincronizar_estado(membresia)
        if membresia.estado != estado_previo:
            db.commit()
            db.refresh(membresia)

        response: MembresiaResponse = _membresia_to_response(membresia)

        if membresia.estado == "activa":
            dias = response.dias_restantes or 0
            mensaje = (
                f"⚠️ Tu membresía vence en {dias} día(s). ¡Renueva pronto!"
                if dias <= 5
                else f"✅ Membresía activa — {dias} días restantes."
            )
            return EstadoMembresiaCliente(
                tiene_membresia=True,
                acceso_permitido=True,
                membresia=response,
                mensaje=mensaje,
            )

        if membresia.estado == "vencida":
            return EstadoMembresiaCliente(
                tiene_membresia=True,
                acceso_permitido=False,
                membresia=response,
                mensaje="❌ Membresía vencida. Acércate a recepción para renovar.",
            )

        return EstadoMembresiaCliente(
            tiene_membresia=True,
            acceso_permitido=False,
            membresia=response,
            mensaje="🚫 Membresía cancelada. Contacta a un administrador.",
        )

    @staticmethod
    def obtener_pagos(user: User, db: Session) -> list[PagoResponse]:
        pagos = (
            db.query(Pago)
            .filter(Pago.user_id == user.id)
            .order_by(Pago.fecha.desc())
            .all()
        )
        return [PagoResponse.model_validate(p) for p in pagos]

    @staticmethod
    def generar_qr(user: User) -> QRResponse:
        qr_data = construir_qr_data(user.id, user.email)  # ← usa qr_utils
        return QRResponse(
            user_id=user.id,
            qr_data=qr_data,
            qr_base64=_qr_a_base64(qr_data),
            generado_en=_ahora_utc(),
        )

    @staticmethod
    def obtener_dashboard(user: User, db: Session) -> DashboardResponse:
        todos_los_pagos = PanelService.obtener_pagos(user, db)
        return DashboardResponse(
            perfil=PanelService.obtener_perfil(user),
            membresia=PanelService.obtener_membresia(user, db),
            ultimos_pagos=todos_los_pagos[:5],
            total_pagos=len(todos_los_pagos),
        )
