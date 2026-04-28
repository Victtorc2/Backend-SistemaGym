# app/routes/pagos.py
# Endpoints del módulo de pagos

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminRequired, get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.schemas.pago import PagoConMembresiaResponse, PagoCreate, PagoListResponse
from app.services.pago_service import PagoService

router = APIRouter(prefix="/pagos", tags=["Pagos"])


# ── POST /pagos — solo admin ──────────────────────────────────────────────────

@router.post(
    "",
    response_model=PagoConMembresiaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar pago",
    description=(
        "**Solo admin.** Registra un pago y actualiza automáticamente la membresía "
        "en la misma transacción:\n\n"
        "- Membresía **vencida** → se **reactiva** con vigencia desde hoy\n"
        "- Membresía **activa** → se **extiende** `fecha_fin` según el tipo\n"
        "- Membresía **cancelada** → error 400 (no se puede pagar)"
    ),
)
def registrar_pago(
    data: PagoCreate,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return PagoService.registrar(data, db)


# ── GET /pagos/user/{user_id} — solo admin ────────────────────────────────────

@router.get(
    "/user/{user_id}",
    response_model=PagoListResponse,
    summary="Pagos de un usuario (admin)",
    description="**Solo admin.** Lista todos los pagos de cualquier usuario.",
)
def pagos_por_usuario(
    user_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return PagoService.obtener_por_usuario(user_id, db)


# ── GET /pagos/membresia/{membresia_id} — solo admin ─────────────────────────

@router.get(
    "/membresia/{membresia_id}",
    response_model=PagoListResponse,
    summary="Pagos de una membresía (admin)",
    description="**Solo admin.** Lista todos los pagos registrados para una membresía.",
)
def pagos_por_membresia(
    membresia_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return PagoService.obtener_por_membresia(membresia_id, db)


# ── GET /pagos/me — cliente autenticado ──────────────────────────────────────

@router.get(
    "/me",
    response_model=PagoListResponse,
    summary="Mis pagos",
    description="**Cliente autenticado.** Devuelve el historial de pagos propios.",
)
def mis_pagos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # El cliente solo consulta sus propios pagos — user_id viene del token
    return PagoService.obtener_por_usuario(current_user.id, db)
