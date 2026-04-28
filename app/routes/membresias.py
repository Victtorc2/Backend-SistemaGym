# app/routes/membresias.py
# Endpoints del módulo de membresías

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminRequired, get_current_user, require_role
from app.database.connection import get_db
from app.models.user import User
from app.schemas.membresia import (
    MembresiaCreate,
    MembresiaListResponse,
    MembresiaResponse,
    MembresiaUpdate,
)
from app.services.membresia_service import MembresiaService

router = APIRouter(prefix="/membresias", tags=["Membresías"])


# ── POST /membresias — solo admin ─────────────────────────────────────────────

@router.post(
    "",
    response_model=MembresiaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear membresía",
    description=(
        "**Solo admin.** Crea una membresía para un cliente. "
        "Si `fecha_fin` se omite, se calcula automáticamente según el tipo: "
        "mensual=30d, trimestral=90d, semestral=180d, anual=365d."
    ),
)
def crear_membresia(
    data: MembresiaCreate,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return MembresiaService.crear(data, db)


# ── GET /membresias/user/{user_id} — solo admin ───────────────────────────────

@router.get(
    "/user/{user_id}",
    response_model=MembresiaListResponse,
    summary="Historial de membresías de un usuario",
    description="**Solo admin.** Devuelve todas las membresías del usuario + la activa destacada.",
)
def obtener_membresias_por_usuario(
    user_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return MembresiaService.obtener_por_usuario(user_id, db)


# ── GET /membresias/me — cliente autenticado ──────────────────────────────────

@router.get(
    "/me",
    response_model=MembresiaListResponse,
    summary="Mis membresías",
    description="**Cliente autenticado.** Devuelve el historial propio con la membresía activa.",
)
def mis_membresias(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # El cliente solo puede ver sus propias membresías
    return MembresiaService.obtener_por_usuario(current_user.id, db)


# ── GET /membresias/me/activa — cliente autenticado ───────────────────────────

@router.get(
    "/me/activa",
    response_model=MembresiaResponse,
    summary="Mi membresía activa",
    description="**Cliente autenticado.** Retorna únicamente la membresía activa actual. 404 si no tiene.",
)
def mi_membresia_activa(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return MembresiaService.obtener_activa(current_user.id, db)


# ── PATCH /membresias/{id} — solo admin ──────────────────────────────────────

@router.patch(
    "/{membresia_id}",
    response_model=MembresiaResponse,
    summary="Actualizar membresía",
    description=(
        "**Solo admin.** Actualiza campos de una membresía (PATCH semántico). "
        "Solo se modifica lo que se envía en el body."
    ),
)
def actualizar_membresia(
    membresia_id: int,
    data: MembresiaUpdate,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return MembresiaService.actualizar(membresia_id, data, db)


# ── POST /membresias/admin/sincronizar — mantenimiento ───────────────────────

@router.post(
    "/admin/sincronizar-vencimientos",
    summary="Sincronizar membresías vencidas",
    description=(
        "**Solo admin.** Marca como 'vencida' todas las membresías activas cuya "
        "`fecha_fin` ya pasó. Útil como tarea de mantenimiento."
    ),
)
def sincronizar_vencimientos(
    _: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    return MembresiaService.sincronizar_vencimientos(db)
