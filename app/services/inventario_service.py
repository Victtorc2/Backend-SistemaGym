# app/services/inventario_service.py
# Lógica de negocio del módulo de inventario
#
# DISEÑO PARA VENTAS:
#   La función pública `descontar_stock(producto_id, cantidad, referencia, db)`
#   es la única interfaz que VentasService debe llamar para reducir stock.
#   No llama a ningún endpoint HTTP — es service-to-service directo.

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.movimiento_inventario import MovimientoInventario
from app.models.producto import Producto
from app.schemas.movimiento import (
    MovimientoListResponse,
    MovimientoResponse,
    OperacionInventarioResponse,
)
from app.schemas.producto import (
    ProductoCreate,
    ProductoListResponse,
    ProductoResponse,
    ProductoUpdate,
)


# ── Helpers internos ──────────────────────────────────────────────────────────

def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _get_producto_activo_o_404(producto_id: int, db: Session) -> Producto:
    """Busca un producto activo o lanza 404 con mensaje descriptivo."""
    p = db.query(Producto).filter(Producto.id == producto_id).first()
    if not p:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Producto con id={producto_id} no encontrado",
        )
    if not p.estado:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Producto '{p.nombre}' está desactivado y no acepta movimientos",
        )
    return p


def _producto_a_response(p: Producto) -> ProductoResponse:
    data = ProductoResponse.model_validate(p)
    data.stock_bajo = p.stock_bajo   # propiedad calculada del modelo
    return data


def _registrar_movimiento(
    *,
    producto: Producto,
    tipo: str,
    cantidad: int,
    motivo: str,
    referencia: str | None,
    db: Session,
) -> MovimientoInventario:
    """
    Crea el registro de movimiento con snapshot del stock resultante.
    NO hace commit — el llamador gestiona la transacción completa.
    """
    mov = MovimientoInventario(
        producto_id=producto.id,
        tipo=tipo,
        cantidad=cantidad,
        motivo=motivo,
        referencia=referencia,
        stock_resultante=producto.stock,   # ya actualizado por el llamador
        fecha=_ahora_utc(),
    )
    db.add(mov)
    return mov


def _construir_respuesta_operacion(
    movimiento: MovimientoInventario,
    producto: Producto,
    stock_anterior: int,
) -> OperacionInventarioResponse:
    alerta = producto.stock_bajo
    if alerta:
        mensaje = (
            f"⚠️ Stock bajo: {producto.stock} unidades "
            f"(mínimo: {producto.stock_minimo}). Reponer pronto."
        )
    else:
        mensaje = (
            f"✅ Operación exitosa. Stock actualizado: "
            f"{stock_anterior} → {producto.stock} unidades."
        )
    return OperacionInventarioResponse(
        movimiento=MovimientoResponse.model_validate(movimiento),
        producto_nombre=producto.nombre,
        stock_anterior=stock_anterior,
        stock_actual=producto.stock,
        alerta_stock_bajo=alerta,
        mensaje=mensaje,
    )


# ── API pública del servicio ──────────────────────────────────────────────────

class InventarioService:

    # ════════════════════════════════════════════════════════════════
    # PRODUCTOS
    # ════════════════════════════════════════════════════════════════

    @staticmethod
    def crear_producto(data: ProductoCreate, db: Session) -> ProductoResponse:
        """Crea un producto nuevo. El stock inicial se registra como movimiento."""
        p = Producto(
            nombre=data.nombre,
            marca=data.marca,
            descripcion=data.descripcion,
            precio=float(data.precio),
            stock=data.stock,
            stock_minimo=data.stock_minimo,
        )
        db.add(p)
        db.flush()   # obtener p.id antes del commit

        # Si viene con stock inicial → registrarlo como movimiento "inicial"
        if data.stock > 0:
            _registrar_movimiento(
                producto=p,
                tipo="entrada",
                cantidad=data.stock,
                motivo="inicial",
                referencia=None,
                db=db,
            )

        db.commit()
        db.refresh(p)
        return _producto_a_response(p)

    @staticmethod
    def listar_productos(
        db: Session,
        solo_activos: bool = True,
        solo_stock_bajo: bool = False,
    ) -> ProductoListResponse:
        """
        Lista productos con filtros opcionales.
        Usa una sola query con COUNT(stock_bajo) — sin N+1.
        """
        q = db.query(Producto)
        if solo_activos:
            q = q.filter(Producto.estado == True)  # noqa: E712
        if solo_stock_bajo:
            q = q.filter(Producto.stock <= Producto.stock_minimo)

        productos = q.order_by(Producto.nombre.asc()).all()

        # Contar stock bajo en Python (evita subconsulta extra)
        con_stock_bajo = sum(1 for p in productos if p.stock_bajo)

        return ProductoListResponse(
            total=len(productos),
            productos=[_producto_a_response(p) for p in productos],
            con_stock_bajo=con_stock_bajo,
        )

    @staticmethod
    def obtener_producto(producto_id: int, db: Session) -> ProductoResponse:
        p = db.query(Producto).filter(Producto.id == producto_id).first()
        if not p:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Producto con id={producto_id} no encontrado",
            )
        return _producto_a_response(p)

    @staticmethod
    def actualizar_producto(
        producto_id: int, data: ProductoUpdate, db: Session
    ) -> ProductoResponse:
        """PATCH semántico — solo modifica los campos enviados."""
        p = db.query(Producto).filter(Producto.id == producto_id).first()
        if not p:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Producto con id={producto_id} no encontrado",
            )

        for campo, valor in data.model_dump(exclude_unset=True).items():
            setattr(p, campo, valor)

        db.commit()
        db.refresh(p)
        return _producto_a_response(p)

    @staticmethod
    def desactivar_producto(producto_id: int, db: Session) -> ProductoResponse:
        """Baja lógica — el producto no se elimina de la BD."""
        p = db.query(Producto).filter(Producto.id == producto_id).first()
        if not p:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Producto con id={producto_id} no encontrado",
            )
        if not p.estado:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El producto '{p.nombre}' ya está desactivado",
            )
        p.estado = False
        db.commit()
        db.refresh(p)
        return _producto_a_response(p)

    # ════════════════════════════════════════════════════════════════
    # MOVIMIENTOS DE INVENTARIO
    # ════════════════════════════════════════════════════════════════

    @staticmethod
    def registrar_entrada(
        producto_id: int,
        cantidad: int,
        motivo: str,
        referencia: str | None,
        db: Session,
    ) -> OperacionInventarioResponse:
        """
        Suma `cantidad` al stock del producto.
        Transacción atómica: stock + movimiento o rollback.
        """
        p = _get_producto_activo_o_404(producto_id, db)
        stock_anterior = p.stock

        try:
            p.stock += cantidad
            mov = _registrar_movimiento(
                producto=p, tipo="entrada",
                cantidad=cantidad, motivo=motivo,
                referencia=referencia, db=db,
            )
            db.commit()
            db.refresh(p)
            db.refresh(mov)
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error al registrar la entrada: {exc}",
            ) from exc

        return _construir_respuesta_operacion(mov, p, stock_anterior)

    @staticmethod
    def registrar_salida(
        producto_id: int,
        cantidad: int,
        motivo: str,
        referencia: str | None,
        db: Session,
    ) -> OperacionInventarioResponse:
        """
        Resta `cantidad` del stock.
        Valida stock suficiente antes de operar.
        """
        p = _get_producto_activo_o_404(producto_id, db)

        if p.stock < cantidad:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Stock insuficiente. Disponible: {p.stock} | "
                    f"Solicitado: {cantidad}"
                ),
            )

        stock_anterior = p.stock

        try:
            p.stock -= cantidad
            mov = _registrar_movimiento(
                producto=p, tipo="salida",
                cantidad=cantidad, motivo=motivo,
                referencia=referencia, db=db,
            )
            db.commit()
            db.refresh(p)
            db.refresh(mov)
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error al registrar la salida: {exc}",
            ) from exc

        return _construir_respuesta_operacion(mov, p, stock_anterior)

    # ────────────────────────────────────────────────────────────────
    # FUNCIÓN REUTILIZABLE PARA VENTAS (service-to-service)
    # ────────────────────────────────────────────────────────────────

    @staticmethod
    def descontar_stock(
        producto_id: int,
        cantidad: int,
        db: Session,
        referencia: str | None = None,
    ) -> tuple[bool, str]:
        """
        Interfaz pública para que VentasService descuente stock sin pasar por HTTP.

        USO EN VENTAS:
            from app.services.inventario_service import InventarioService
            ok, msg = InventarioService.descontar_stock(
                producto_id=item.producto_id,
                cantidad=item.cantidad,
                referencia=f"VENTA-{venta_id}",
                db=db,
            )
            if not ok:
                raise HTTPException(400, msg)

        Retorna:
            (True, mensaje_ok) si el descuento fue exitoso
            (False, mensaje_error) si no hay stock suficiente o el producto no existe

        IMPORTANTE: No hace commit — el llamador (VentasService) gestiona
        la transacción completa junto con el registro de la venta.
        """
        p = db.query(Producto).filter(
            Producto.id == producto_id, Producto.estado == True  # noqa: E712
        ).first()

        if not p:
            return False, f"Producto id={producto_id} no encontrado o inactivo"

        if p.stock < cantidad:
            return False, (
                f"Stock insuficiente para '{p.nombre}'. "
                f"Disponible: {p.stock} | Solicitado: {cantidad}"
            )

        p.stock -= cantidad
        _registrar_movimiento(
            producto=p, tipo="salida",
            cantidad=cantidad, motivo="venta",
            referencia=referencia, db=db,
        )
        # SIN db.commit() — VentasService hará el commit de toda la transacción
        return True, f"Stock de '{p.nombre}' actualizado: {p.stock + cantidad} → {p.stock}"

    # ════════════════════════════════════════════════════════════════
    # CONSULTAS
    # ════════════════════════════════════════════════════════════════

    @staticmethod
    def historial_movimientos(
        producto_id: int,
        db: Session,
        limit: int = 50,
    ) -> MovimientoListResponse:
        """Historial paginado de movimientos de un producto específico."""
        p = db.query(Producto).filter(Producto.id == producto_id).first()
        if not p:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Producto con id={producto_id} no encontrado",
            )

        movimientos = (
            db.query(MovimientoInventario)
            .filter(MovimientoInventario.producto_id == producto_id)
            .order_by(MovimientoInventario.fecha.desc())
            .limit(limit)
            .all()
        )

        # Count total sin LIMIT (una query extra eficiente)
        total = (
            db.query(func.count(MovimientoInventario.id))
            .filter(MovimientoInventario.producto_id == producto_id)
            .scalar()
        )

        return MovimientoListResponse(
            total=total,
            movimientos=[MovimientoResponse.model_validate(m) for m in movimientos],
        )

    @staticmethod
    def productos_stock_bajo(db: Session) -> ProductoListResponse:
        """Retorna todos los productos activos con stock <= stock_minimo."""
        productos = (
            db.query(Producto)
            .filter(
                Producto.estado == True,  # noqa: E712
                Producto.stock <= Producto.stock_minimo,
            )
            .order_by(Producto.stock.asc())   # los más críticos primero
            .all()
        )

        return ProductoListResponse(
            total=len(productos),
            productos=[_producto_a_response(p) for p in productos],
            con_stock_bajo=len(productos),
        )

    @staticmethod
    def verificar_stock_disponible(producto_id: int, cantidad: int, db: Session) -> dict:
        """
        Verifica si hay stock disponible antes de intentar una operación.
        Útil para el frontend antes de confirmar una venta.
        """
        p = db.query(Producto).filter(Producto.id == producto_id).first()
        if not p:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Producto con id={producto_id} no encontrado",
            )
        disponible = p.stock >= cantidad
        return {
            "producto_id": producto_id,
            "nombre": p.nombre,
            "stock_actual": p.stock,
            "cantidad_solicitada": cantidad,
            "disponible": disponible,
            "faltante": max(0, cantidad - p.stock),
        }
