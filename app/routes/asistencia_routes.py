# app/routes/asistencia_routes.py
# Endpoints del módulo de asistencias / control de acceso

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminRequired, AnyAuthRequired, get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.schemas.asistencia import (
    AccesoResponse,
    AsistenciaListResponse,
    AsistenciaManualRequest,
    AsistenciaQRRequest,
)
from app.services.asistencia_service import AsistenciaService

router = APIRouter(prefix="/asistencias", tags=["🚪 Asistencias / Acceso"])


# ── POST /asistencias/qr ──────────────────────────────────────────────────────
# Protegido por admin.
# Razón: el lector de QR del gym es un dispositivo del staff (recepción)
# que usa credenciales de admin. Esto evita abuso desde internet.
# Alternativa para IoT/kiosko público: usar API Key fija + rate limiting por IP.

@router.post(
    "/qr",
    response_model=AccesoResponse,
    status_code=status.HTTP_200_OK,
    summary="Validar acceso por QR",
    description=(
        "**Solo admin / recepción.** Escanea el QR del cliente y evalúa acceso.\n\n"
        "Flujo interno:\n"
        "1. Verifica firma HMAC del QR (detecta QRs manipulados)\n"
        "2. Verifica que el email del QR coincide con la BD\n"
        "3. Busca membresía activa + sincroniza vencimiento\n"
        "4. Evita duplicados en ventana de 5 minutos\n"
        "5. Registra asistencia si todo OK\n\n"
        "**Formato QR esperado:** `GYM::{user_id}::{email}::{firma_hmac}`\n\n"
        "Siempre retorna 200 — el campo `acceso_permitido` indica el resultado."
    ),
)
def registrar_por_qr(
    body: AsistenciaQRRequest,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return AsistenciaService.registrar_por_qr(body.qr_data, db)


# ── POST /asistencias/manual ──────────────────────────────────────────────────

@router.post(
    "/manual",
    response_model=AccesoResponse,
    status_code=status.HTTP_200_OK,
    summary="Registrar asistencia manual",
    description=(
        "**Solo admin.** Registra la asistencia de un cliente por su `user_id`.\n\n"
        "Útil cuando el cliente no tiene su QR disponible.\n"
        "Aplica la misma validación de membresía que el endpoint QR.\n"
        "No bloquea por duplicado reciente (el admin tiene intención explícita)."
    ),
)
def registrar_manual(
    body: AsistenciaManualRequest,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return AsistenciaService.registrar_manual(body.user_id, db)


# ── GET /asistencias/hoy ──────────────────────────────────────────────────────

@router.get(
    "/hoy",
    summary="Resumen de asistencias de hoy",
    description="**Solo admin.** Total de ingresos hoy + últimos 10 registros.",
)
def asistencias_hoy(
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return AsistenciaService.resumen_hoy(db)


# ── GET /asistencias/user/{user_id} ──────────────────────────────────────────

@router.get(
    "/user/{user_id}",
    response_model=AsistenciaListResponse,
    summary="Historial de asistencias de un usuario (admin)",
    description="**Solo admin.** Lista todas las asistencias de cualquier cliente.",
)
def historial_por_usuario(
    user_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return AsistenciaService.historial_por_usuario(user_id, db)


# ── GET /asistencias/me ───────────────────────────────────────────────────────

@router.get(
    "/me",
    response_model=AsistenciaListResponse,
    summary="Mis asistencias",
    description="**Cliente autenticado.** Historial de sus propios ingresos al gimnasio.",
)
def mis_asistencias(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return AsistenciaService.mi_historial(current_user.id, db)
