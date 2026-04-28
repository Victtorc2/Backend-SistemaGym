# app/routes/panel_routes.py
# Panel de autoservicio del cliente — todos los endpoints requieren JWT

import base64

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.dependencies import AnyAuthRequired, get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.schemas.panel import (
    DashboardResponse,
    EstadoMembresiaCliente,
    PerfilResponse,
    QRResponse,
)
from app.schemas.pago import PagoListResponse
from app.services.panel_service import PanelService

router = APIRouter(prefix="/me", tags=["📱 Panel del Cliente"])


# ── GET /me ───────────────────────────────────────────────────────────────────

@router.get(
    "",
    response_model=PerfilResponse,
    summary="Mi perfil",
    description="Devuelve el perfil completo del usuario autenticado.",
)
def mi_perfil(current_user: User = AnyAuthRequired):
    return PanelService.obtener_perfil(current_user)


# ── GET /me/membresia ─────────────────────────────────────────────────────────

@router.get(
    "/membresia",
    response_model=EstadoMembresiaCliente,
    summary="Mi membresía",
    description=(
        "Estado actual de la membresía con indicador de acceso y mensaje UI-ready.\n\n"
        "| Estado | `acceso_permitido` | Descripción |\n"
        "|--------|-------------------|-------------|\n"
        "| activa | `true` | Vigente, incluye días restantes |\n"
        "| activa ≤5 días | `true` | Aviso de vencimiento próximo |\n"
        "| vencida | `false` | Requiere renovación |\n"
        "| cancelada | `false` | Requiere contacto con admin |\n"
        "| sin membresía | `false` | No registrada aún |"
    ),
)
def mi_membresia(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return PanelService.obtener_membresia(current_user, db)


# ── GET /me/pagos ─────────────────────────────────────────────────────────────

@router.get(
    "/pagos",
    response_model=PagoListResponse,
    summary="Mis pagos",
    description="Historial completo de pagos ordenado del más reciente al más antiguo.",
)
def mis_pagos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pagos = PanelService.obtener_pagos(current_user, db)
    return PagoListResponse(total=len(pagos), pagos=pagos)


# ── GET /me/qr ────────────────────────────────────────────────────────────────

@router.get(
    "/qr",
    response_model=QRResponse,
    summary="Mi QR de acceso (JSON + base64)",
    description=(
        "Genera el QR único firmado criptográficamente.\n\n"
        "**Seguridad:**\n"
        "- Firmado con HMAC-SHA256 usando `SECRET_KEY`\n"
        "- Verificable sin BD: `GYM::{user_id}::{email}::{firma_hmac}`\n"
        "- Determinista: siempre el mismo QR para el mismo usuario\n"
        "- Revocar todos: cambiar `SECRET_KEY` en `.env`\n\n"
        "**Uso en frontend:**\n"
        "```html\n"
        '<img src="data:image/png;base64,{{ qr_base64 }}" />\n'
        "```"
    ),
)
def mi_qr_json(current_user: User = AnyAuthRequired):
    return PanelService.generar_qr(current_user)


# ── GET /me/qr/imagen ─────────────────────────────────────────────────────────

@router.get(
    "/qr/imagen",
    summary="Mi QR de acceso (imagen PNG)",
    description=(
        "Retorna el QR directamente como `image/png`.\n\n"
        "Útil para `<img src='/me/qr/imagen'>` con el header `Authorization`."
    ),
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def mi_qr_imagen(current_user: User = AnyAuthRequired):
    qr_response = PanelService.generar_qr(current_user)
    png_bytes = base64.b64decode(qr_response.qr_base64)
    return Response(content=png_bytes, media_type="image/png")


# ── GET /me/dashboard ─────────────────────────────────────────────────────────

@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Dashboard completo (todo en uno)",
    description=(
        "**Endpoint todo-en-uno:** perfil + membresía + últimos 5 pagos.\n\n"
        "Ideal para la pantalla principal de la app móvil — **1 request = todo**."
    ),
)
def mi_dashboard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return PanelService.obtener_dashboard(current_user, db)
