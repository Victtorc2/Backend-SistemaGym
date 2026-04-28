# app/services/asistencia_service.py
# Lógica de control de acceso por QR y registro de asistencias

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.qr_utils import QRInvalidoError, verificar_y_parsear_qr
from app.models.asistencia import Asistencia
from app.models.membresia import Membresia
from app.models.user import User
from app.schemas.asistencia import (
    AccesoResponse,
    AsistenciaListResponse,
    AsistenciaResponse,
)
from app.services.membresia_service import _sincronizar_estado  # noqa: PLC2701


# ── Helpers internos ──────────────────────────────────────────────────────────

def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _normalizar_tz(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _get_usuario_o_404(user_id: int, db: Session) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con id={user_id} no encontrado",
        )
    return user


def _obtener_membresia_activa(user_id: int, db: Session) -> Membresia | None:
    """
    Busca la membresía activa más reciente del usuario.
    Si existe y está vencida, la marca como tal y persiste.
    """
    membresia = (
        db.query(Membresia)
        .filter(Membresia.user_id == user_id, Membresia.estado == "activa")
        .order_by(Membresia.fecha_fin.desc())
        .first()
    )

    if membresia is None:
        return None

    # Sincronizar vencimiento y persistir si cambió
    estado_previo = membresia.estado
    _sincronizar_estado(membresia)
    if membresia.estado != estado_previo:
        db.commit()
        db.refresh(membresia)
        return None   # Ya no está activa tras la sincronización

    return membresia


def _hay_asistencia_reciente(user_id: int, db: Session, minutos: int = 5) -> bool:
    """
    Evita registros duplicados: retorna True si ya hay una asistencia
    en los últimos `minutos` para el mismo usuario.
    Protege contra escaneos accidentales repetidos.
    """
    umbral = _ahora_utc() - timedelta(minutes=minutos)
    existente = (
        db.query(Asistencia)
        .filter(
            Asistencia.user_id == user_id,
            Asistencia.fecha_hora >= umbral,
        )
        .first()
    )
    return existente is not None


def _registrar_asistencia(
    user_id: int,
    metodo: str,
    db: Session,
) -> Asistencia:
    """Crea y persiste el registro de asistencia. Llamar solo después de validar."""
    asistencia = Asistencia(
        user_id=user_id,
        fecha_hora=_ahora_utc(),
        metodo=metodo,
    )
    db.add(asistencia)
    db.commit()
    db.refresh(asistencia)
    return asistencia


def _evaluar_acceso(
    user: User,
    membresia: Membresia | None,
    metodo: str,
    db: Session,
    omitir_duplicado: bool = False,
) -> AccesoResponse:
    """
    Núcleo de la lógica de control de acceso. Reutilizado por QR y manual.

    Flujo:
    1. Usuario desactivado → denegar
    2. Sin membresía activa → denegar
    3. Duplicado reciente (< 5 min) → denegar con mensaje especial
    4. Todo OK → registrar asistencia y permitir
    """
    # ── 1. Cuenta desactivada ─────────────────────────────────────────────────
    if not user.estado:
        return AccesoResponse(
            acceso_permitido=False,
            motivo="❌ Cuenta desactivada. Contacta al administrador.",
            asistencia=None,
            usuario_nombre=user.nombre,
        )

    # ── 2. Sin membresía activa ───────────────────────────────────────────────
    if membresia is None:
        return AccesoResponse(
            acceso_permitido=False,
            motivo="❌ Sin membresía activa. Acércate a recepción para renovar.",
            asistencia=None,
            usuario_nombre=user.nombre,
        )

    # ── 3. Duplicado reciente (protección anti-escaneo doble) ─────────────────
    if not omitir_duplicado and _hay_asistencia_reciente(user.id, db):
        return AccesoResponse(
            acceso_permitido=False,
            motivo="⚠️ Asistencia ya registrada hace menos de 5 minutos.",
            asistencia=None,
            usuario_nombre=user.nombre,
            membresia_vence=membresia.fecha_fin,
        )

    # ── 4. Acceso permitido — registrar asistencia ────────────────────────────
    asistencia = _registrar_asistencia(user.id, metodo, db)

    fecha_fin = _normalizar_tz(membresia.fecha_fin)
    dias = (fecha_fin - _ahora_utc()).days

    if dias <= 5:
        motivo = f"✅ Acceso permitido — ⚠️ membresía vence en {dias} día(s)."
    else:
        motivo = f"✅ Acceso permitido. Membresía válida hasta {fecha_fin.strftime('%d/%m/%Y')}."

    return AccesoResponse(
        acceso_permitido=True,
        motivo=motivo,
        asistencia=AsistenciaResponse.model_validate(asistencia),
        usuario_nombre=user.nombre,
        membresia_vence=membresia.fecha_fin,
    )


# ── Servicio público ──────────────────────────────────────────────────────────

class AsistenciaService:

    # ── Registro por QR ───────────────────────────────────────────────────────

    @staticmethod
    def registrar_por_qr(qr_data: str, db: Session) -> AccesoResponse:
        """
        Flujo completo de acceso por QR:

        1. Parsear y verificar firma HMAC del QR → extrae (user_id, email)
        2. Verificar que el email del QR coincide con el de la BD (anti-spoofing)
        3. Verificar membresía activa + vencimiento
        4. Evitar duplicados en ventana de 5 minutos
        5. Registrar asistencia

        Decisión de seguridad: este endpoint requiere autenticación admin.
        Razón: el lector de QR del gym es un dispositivo del staff (tablet/PC
        de recepción) que usa credenciales de admin. Así evitamos que cualquier
        persona desde internet inunde la tabla de asistencias. Si en el futuro
        se necesita endpoint público, se debe añadir rate limiting por IP.
        """
        # ── Parsear y verificar firma ─────────────────────────────────────────
        try:
            user_id, email_del_qr = verificar_y_parsear_qr(qr_data)
        except QRInvalidoError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"QR inválido: {e}",
            )

        # ── Buscar usuario ────────────────────────────────────────────────────
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Usuario id={user_id} del QR no existe en el sistema.",
            )

        # ── Verificar que el email del QR coincide con el de la BD ────────────
        # Protección extra: evita usar un QR de otro sistema con user_id válido
        if user.email.lower() != email_del_qr.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El email del QR no coincide con el usuario registrado.",
            )

        # ── Evaluar acceso ────────────────────────────────────────────────────
        membresia = _obtener_membresia_activa(user_id, db)
        return _evaluar_acceso(user, membresia, metodo="qr", db=db)

    # ── Registro manual (admin) ───────────────────────────────────────────────

    @staticmethod
    def registrar_manual(user_id: int, db: Session) -> AccesoResponse:
        """
        Admin registra asistencia manualmente (cliente sin teléfono, etc.).
        Misma lógica de validación que QR, pero omite el check de duplicado
        porque el admin tiene intención explícita.
        """
        user = _get_usuario_o_404(user_id, db)
        membresia = _obtener_membresia_activa(user_id, db)
        return _evaluar_acceso(
            user, membresia, metodo="manual", db=db, omitir_duplicado=True
        )

    # ── Historial por usuario (admin) ─────────────────────────────────────────

    @staticmethod
    def historial_por_usuario(user_id: int, db: Session) -> AsistenciaListResponse:
        """Admin consulta el historial completo de asistencias de un cliente."""
        _get_usuario_o_404(user_id, db)

        asistencias = (
            db.query(Asistencia)
            .filter(Asistencia.user_id == user_id)
            .order_by(Asistencia.fecha_hora.desc())
            .all()
        )
        return AsistenciaListResponse(
            total=len(asistencias),
            asistencias=[AsistenciaResponse.model_validate(a) for a in asistencias],
        )

    # ── Historial propio (cliente) ────────────────────────────────────────────

    @staticmethod
    def mi_historial(user_id: int, db: Session) -> AsistenciaListResponse:
        """Cliente consulta sus propias asistencias."""
        asistencias = (
            db.query(Asistencia)
            .filter(Asistencia.user_id == user_id)
            .order_by(Asistencia.fecha_hora.desc())
            .all()
        )
        return AsistenciaListResponse(
            total=len(asistencias),
            asistencias=[AsistenciaResponse.model_validate(a) for a in asistencias],
        )

    # ── Resumen general (admin) ───────────────────────────────────────────────

    @staticmethod
    def resumen_hoy(db: Session) -> dict:
        """Admin ve cuántos clientes ingresaron hoy."""
        inicio_hoy = _ahora_utc().replace(hour=0, minute=0, second=0, microsecond=0)
        asistencias_hoy = (
            db.query(Asistencia)
            .filter(Asistencia.fecha_hora >= inicio_hoy)
            .order_by(Asistencia.fecha_hora.desc())
            .all()
        )
        por_metodo = {"qr": 0, "manual": 0}
        for a in asistencias_hoy:
            por_metodo[a.metodo] = por_metodo.get(a.metodo, 0) + 1

        return {
            "fecha": inicio_hoy.strftime("%Y-%m-%d"),
            "total_ingresos_hoy": len(asistencias_hoy),
            "por_metodo": por_metodo,
            "ultimos_ingresos": [
                AsistenciaResponse.model_validate(a) for a in asistencias_hoy[:10]
            ],
        }
