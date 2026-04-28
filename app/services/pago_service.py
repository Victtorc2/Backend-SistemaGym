# app/services/pago_service.py
# Lógica de negocio de pagos — transacciones atómicas pago + membresía

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.membresia import DURACION_DIAS, Membresia
from app.models.pago import Pago
from app.models.user import User
from app.schemas.membresia import MembresiaResponse
from app.schemas.pago import (
    PagoConMembresiaResponse,
    PagoCreate,
    PagoListResponse,
    PagoResponse,
)


# ── Helpers internos ──────────────────────────────────────────────────────────

def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _normalizar_tz(dt: datetime) -> datetime:
    """
    MySQL puede devolver datetimes sin tzinfo aunque la columna sea DATETIME(tz).
    Esta función garantiza que siempre tengamos un datetime con UTC.
    """
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _calcular_dias_restantes(membresia: Membresia) -> int:
    fecha_fin = _normalizar_tz(membresia.fecha_fin)
    return (fecha_fin - _ahora_utc()).days


def _membresia_a_response(membresia: Membresia) -> MembresiaResponse:
    data = MembresiaResponse.model_validate(membresia)
    data.dias_restantes = _calcular_dias_restantes(membresia)
    return data


def _get_usuario_o_404(user_id: int, db: Session) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con id={user_id} no encontrado",
        )
    return user


def _get_membresia_o_404(membresia_id: int, db: Session) -> Membresia:
    m = db.query(Membresia).filter(Membresia.id == membresia_id).first()
    if not m:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Membresía con id={membresia_id} no encontrada",
        )
    return m


def _aplicar_pago_a_membresia(
    membresia: Membresia,
) -> tuple[Membresia, str, str]:
    """
    Aplica la lógica de extensión/reactivación sobre la membresía en memoria.
    NO hace commit — el llamador maneja la transacción completa.

    Retorna:
        (membresia_modificada, accion: "reactivada"|"extendida", mensaje)

    Reglas:
        - cancelada  → 400 (no se puede pagar una membresía cancelada)
        - vencida    → reactivar: estado="activa", fecha_inicio=ahora, fecha_fin=ahora+duración
        - activa     → extender:  fecha_fin += duración
    """
    if membresia.estado == "cancelada":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"La membresía id={membresia.id} está cancelada. "
                "No se puede registrar un pago sobre una membresía cancelada."
            ),
        )

    dias = DURACION_DIAS[membresia.tipo]
    extension = timedelta(days=dias)
    ahora = _ahora_utc()

    if membresia.estado == "vencida":
        # Reactivar desde hoy
        membresia.estado = "activa"
        membresia.fecha_inicio = ahora
        membresia.fecha_fin = ahora + extension
        accion = "reactivada"
        mensaje = (
            f"Membresía reactivada. Nueva vigencia: {dias} días "
            f"({membresia.fecha_fin.strftime('%Y-%m-%d')})."
        )

    else:
        # Extender desde la fecha_fin actual (no desde hoy, para no perder días)
        fecha_fin_actual = _normalizar_tz(membresia.fecha_fin)
        membresia.fecha_fin = fecha_fin_actual + extension
        accion = "extendida"
        mensaje = (
            f"Membresía extendida {dias} días. "
            f"Nueva fecha de vencimiento: {membresia.fecha_fin.strftime('%Y-%m-%d')}."
        )

    return membresia, accion, mensaje


# ── Lógica pública ────────────────────────────────────────────────────────────

class PagoService:

    # ── Registrar pago ────────────────────────────────────────────────────────

    @staticmethod
    def registrar(data: PagoCreate, db: Session) -> PagoConMembresiaResponse:
        """
        Registra un pago y actualiza la membresía en una sola transacción atómica.

        Validaciones previas:
        1. El usuario existe
        2. La membresía existe
        3. La membresía pertenece al usuario (user_id coincide)
        4. La membresía no está cancelada

        Lógica de membresía:
        - vencida → reactivar (estado="activa", fecha desde hoy)
        - activa  → extender  (fecha_fin += días del tipo)

        Si cualquier operación falla → rollback automático.
        """
        # ── 1. Validar usuario ────────────────────────────────────────────────
        _get_usuario_o_404(data.user_id, db)

        # ── 2. Validar membresía ──────────────────────────────────────────────
        membresia = _get_membresia_o_404(data.membresia_id, db)

        # ── 3. Validar que la membresía pertenece al usuario ──────────────────
        if membresia.user_id != data.user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"La membresía id={data.membresia_id} pertenece al usuario "
                    f"id={membresia.user_id}, no al usuario id={data.user_id}."
                ),
            )

        # ── 4. Aplicar lógica de membresía (en memoria, sin commit aún) ───────
        membresia, accion, mensaje = _aplicar_pago_a_membresia(membresia)

        # ── 5. Crear el registro de pago ──────────────────────────────────────
        pago = Pago(
            user_id=data.user_id,
            membresia_id=data.membresia_id,
            monto=data.monto,
            metodo=data.metodo,
            fecha=data.fecha or _ahora_utc(),
            referencia=data.referencia,
        )

        # ── 6. Transacción atómica: pago + membresía ──────────────────────────
        try:
            db.add(pago)          # encola el INSERT del pago
            db.flush()            # ejecuta SQL sin commit (pago recibe su id)
            db.commit()           # persiste ambos cambios juntos
            db.refresh(pago)
            db.refresh(membresia)

        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error al persistir el pago: {exc}",
            ) from exc

        return PagoConMembresiaResponse(
            pago=PagoResponse.model_validate(pago),
            membresia_actualizada=_membresia_a_response(membresia),
            accion_membresia=accion,
            mensaje=mensaje,
        )

    # ── Pagos por usuario ─────────────────────────────────────────────────────

    @staticmethod
    def obtener_por_usuario(user_id: int, db: Session) -> PagoListResponse:
        """Devuelve todos los pagos de un usuario, del más reciente al más antiguo."""
        _get_usuario_o_404(user_id, db)

        pagos = (
            db.query(Pago)
            .filter(Pago.user_id == user_id)
            .order_by(Pago.fecha.desc())
            .all()
        )

        return PagoListResponse(
            total=len(pagos),
            pagos=[PagoResponse.model_validate(p) for p in pagos],
        )

    # ── Pagos por membresía ───────────────────────────────────────────────────

    @staticmethod
    def obtener_por_membresia(membresia_id: int, db: Session) -> PagoListResponse:
        """Devuelve todos los pagos asociados a una membresía específica."""
        _get_membresia_o_404(membresia_id, db)

        pagos = (
            db.query(Pago)
            .filter(Pago.membresia_id == membresia_id)
            .order_by(Pago.fecha.desc())
            .all()
        )

        return PagoListResponse(
            total=len(pagos),
            pagos=[PagoResponse.model_validate(p) for p in pagos],
        )
