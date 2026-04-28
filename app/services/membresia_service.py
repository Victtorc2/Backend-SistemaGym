# app/services/membresia_service.py
# Toda la lógica de negocio de membresías — las rutas no contienen lógica aquí

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.membresia import DURACION_DIAS, Membresia
from app.models.user import User
from app.schemas.membresia import MembresiaCreate, MembresiaListResponse, MembresiaResponse, MembresiaUpdate


# ── Helpers internos ──────────────────────────────────────────────────────────

def _ahora() -> datetime:
    """Retorna la hora actual en UTC con timezone info."""
    return datetime.now(timezone.utc)


def _calcular_fecha_fin(fecha_inicio: datetime, tipo: str) -> datetime:
    """Calcula fecha_fin sumando los días según el tipo de membresía."""
    dias = DURACION_DIAS[tipo]
    return fecha_inicio + timedelta(days=dias)


def _sincronizar_estado(membresia: Membresia) -> Membresia:
    """
    Verifica si la membresía debería estar vencida y actualiza el campo en memoria.
    IMPORTANTE: No hace commit — el llamador decide si persistir.
    """
    if membresia.estado == "activa":
        # Normaliza fecha_fin a UTC para comparación segura
        fecha_fin = membresia.fecha_fin
        if fecha_fin.tzinfo is None:
            fecha_fin = fecha_fin.replace(tzinfo=timezone.utc)

        if _ahora() > fecha_fin:
            membresia.estado = "vencida"

    return membresia


def _calcular_dias_restantes(membresia: Membresia) -> int:
    """Días hasta fecha_fin. Negativo si ya venció."""
    fecha_fin = membresia.fecha_fin
    if fecha_fin.tzinfo is None:
        fecha_fin = fecha_fin.replace(tzinfo=timezone.utc)
    delta = fecha_fin - _ahora()
    return delta.days


def _membresia_to_response(membresia: Membresia) -> MembresiaResponse:
    """Convierte ORM → schema incluyendo el campo calculado dias_restantes."""
    data = MembresiaResponse.model_validate(membresia)
    data.dias_restantes = _calcular_dias_restantes(membresia)
    return data


def _get_membresia_o_404(membresia_id: int, db: Session) -> Membresia:
    """Busca la membresía o lanza 404."""
    membresia = db.query(Membresia).filter(Membresia.id == membresia_id).first()
    if not membresia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Membresía con id={membresia_id} no encontrada",
        )
    return membresia


def _get_usuario_o_404(user_id: int, db: Session) -> User:
    """Verifica que el usuario existe o lanza 404."""
    usuario = db.query(User).filter(User.id == user_id).first()
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Usuario con id={user_id} no encontrado",
        )
    return usuario


# ── Lógica pública ────────────────────────────────────────────────────────────

class MembresiaService:

    # ── Crear ─────────────────────────────────────────────────────────────────

    @staticmethod
    def crear(data: MembresiaCreate, db: Session) -> MembresiaResponse:
        """
        Crea una nueva membresía para un usuario.

        Reglas:
        - El usuario debe existir
        - No puede tener ya una membresía activa (evita duplicados)
        - fecha_fin se calcula automáticamente si no se envía
        """
        _get_usuario_o_404(data.user_id, db)

        # ── Verificar membresía activa existente ──────────────────────────────
        activa_existente = (
            db.query(Membresia)
            .filter(Membresia.user_id == data.user_id, Membresia.estado == "activa")
            .first()
        )
        if activa_existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El usuario ya tiene una membresía activa (id={activa_existente.id}). "
                    "Cancélala primero antes de crear una nueva."
                ),
            )

        # ── Calcular fecha_fin si no se proporcionó ────────────────────────────
        fecha_fin = data.fecha_fin or _calcular_fecha_fin(data.fecha_inicio, data.tipo)

        membresia = Membresia(
            user_id=data.user_id,
            tipo=data.tipo,
            precio=data.precio,
            fecha_inicio=data.fecha_inicio,
            fecha_fin=fecha_fin,
            estado="activa",
        )

        db.add(membresia)
        db.commit()
        db.refresh(membresia)
        return _membresia_to_response(membresia)

    # ── Leer por usuario ──────────────────────────────────────────────────────

    @staticmethod
    def obtener_por_usuario(user_id: int, db: Session) -> MembresiaListResponse:
        """
        Devuelve todo el historial de membresías de un usuario.
        Actualiza automáticamente el estado de las vencidas antes de responder.
        """
        _get_usuario_o_404(user_id, db)

        membresias = (
            db.query(Membresia)
            .filter(Membresia.user_id == user_id)
            .order_by(Membresia.created_at.desc())
            .all()
        )

        # Sincronizar vencimientos en lote y persistir cambios si hubo
        hubo_cambios = False
        for m in membresias:
            estado_previo = m.estado
            _sincronizar_estado(m)
            if m.estado != estado_previo:
                hubo_cambios = True

        if hubo_cambios:
            db.commit()
            for m in membresias:
                db.refresh(m)

        activa = next((m for m in membresias if m.estado == "activa"), None)

        return MembresiaListResponse(
            total=len(membresias),
            activa=_membresia_to_response(activa) if activa else None,
            historial=[_membresia_to_response(m) for m in membresias],
        )

    # ── Membresía activa ──────────────────────────────────────────────────────

    @staticmethod
    def obtener_activa(user_id: int, db: Session) -> MembresiaResponse:
        """
        Retorna la membresía activa del usuario.
        Verifica vencimiento al momento de la consulta.
        Lanza 404 si no tiene ninguna activa.
        """
        membresia = (
            db.query(Membresia)
            .filter(Membresia.user_id == user_id, Membresia.estado == "activa")
            .first()
        )

        if not membresia:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="El usuario no tiene una membresía activa",
            )

        # Verificar si ya venció desde la última consulta
        estado_previo = membresia.estado
        _sincronizar_estado(membresia)
        if membresia.estado != estado_previo:
            db.commit()
            db.refresh(membresia)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La membresía acaba de vencer. No hay membresía activa.",
            )

        return _membresia_to_response(membresia)

    # ── Actualizar ────────────────────────────────────────────────────────────

    @staticmethod
    def actualizar(membresia_id: int, data: MembresiaUpdate, db: Session) -> MembresiaResponse:
        """
        Actualiza campos de una membresía (PATCH semántico).
        Solo modifica los campos enviados en el body.
        """
        membresia = _get_membresia_o_404(membresia_id, db)

        # Aplicar solo los campos que vinieron en el request
        campos_actualizables = data.model_dump(exclude_unset=True)

        # Si se cambia tipo pero no fecha_fin → recalcular fecha_fin
        if "tipo" in campos_actualizables and "fecha_fin" not in campos_actualizables:
            inicio = campos_actualizables.get("fecha_inicio", membresia.fecha_inicio)
            campos_actualizables["fecha_fin"] = _calcular_fecha_fin(
                inicio, campos_actualizables["tipo"]
            )

        # Validación: si se reactiva una membresía, verificar que no haya otra activa
        if campos_actualizables.get("estado") == "activa" and membresia.estado != "activa":
            conflicto = (
                db.query(Membresia)
                .filter(
                    Membresia.user_id == membresia.user_id,
                    Membresia.estado == "activa",
                    Membresia.id != membresia_id,
                )
                .first()
            )
            if conflicto:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Ya existe una membresía activa (id={conflicto.id}) para este usuario",
                )

        for campo, valor in campos_actualizables.items():
            setattr(membresia, campo, valor)

        db.commit()
        db.refresh(membresia)
        return _membresia_to_response(membresia)

    # ── Verificar vencimientos en lote (uso interno / tarea programada) ────────

    @staticmethod
    def sincronizar_vencimientos(db: Session) -> dict[str, int]:
        """
        Marca como 'vencida' todas las membresías activas cuya fecha_fin ya pasó.
        Retorna cuántas se actualizaron.
        Útil para un cron job o startup hook.
        """
        ahora = _ahora()
        vencidas = (
            db.query(Membresia)
            .filter(Membresia.estado == "activa", Membresia.fecha_fin < ahora)
            .all()
        )

        for m in vencidas:
            m.estado = "vencida"

        if vencidas:
            db.commit()

        return {"membresias_vencidas_actualizadas": len(vencidas)}
