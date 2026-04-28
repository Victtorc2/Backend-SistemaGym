# app/services/venta_service.py
# Lógica de negocio del módulo de ventas
# Integra con InventarioService.descontar_stock() sin duplicar lógica

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models.detalle_venta import DetalleVenta
from app.models.producto import Producto
from app.models.user import User
from app.models.venta import Venta
from app.schemas.venta import (
    ClienteBusquedaResponse,
    DetalleVentaResponse,
    HistorialDNIResponse,
    VentaCreate,
    VentaListResponse,
    VentaResponse,
)
from app.services.inventario_service import InventarioService


# ── Helpers internos ──────────────────────────────────────────────────────────

def _ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _detalle_a_response(d: DetalleVenta, nombre_producto: str) -> DetalleVentaResponse:
    return DetalleVentaResponse(
        id=d.id,
        producto_id=d.producto_id,
        producto_nombre=nombre_producto,
        cantidad=d.cantidad,
        precio_unitario=float(d.precio_unitario),
        subtotal=float(d.subtotal),
    )


def _venta_a_response(venta: Venta, nombres_productos: dict[int, str]) -> VentaResponse:
    """
    Convierte ORM Venta → VentaResponse.
    nombres_productos: {producto_id: nombre} — precargados para evitar N+1.

    Si el cliente es del gym y no tiene cliente_nombre en la venta,
    usamos el nombre del User (que ya está cargado vía relationship).
    """
    # Resolver nombre del cliente
    nombre = venta.cliente_nombre
    if nombre is None and venta.usuario:
        nombre = venta.usuario.nombre

    # Resolver DNI del cliente (prioridad: campo explícito → dni del user)
    dni = venta.cliente_dni
    if dni is None and venta.usuario:
        dni = venta.usuario.dni

    detalles = [
        _detalle_a_response(d, nombres_productos.get(d.producto_id, "—"))
        for d in venta.detalles
    ]

    return VentaResponse(
        id=venta.id,
        user_id=venta.user_id,
        cliente_nombre=nombre,
        cliente_dni=dni,
        total=float(venta.total),
        metodo_pago=venta.metodo_pago,  # type: ignore[arg-type]
        fecha=venta.fecha,
        created_at=venta.created_at,
        detalles=detalles,
    )


def _cargar_venta_con_detalles(venta_id: int, db: Session) -> Venta:
    """Carga una venta con sus detalles y usuario en una sola query (joinedload)."""
    venta = (
        db.query(Venta)
        .options(
            joinedload(Venta.detalles),
            joinedload(Venta.usuario),
        )
        .filter(Venta.id == venta_id)
        .first()
    )
    if not venta:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Venta con id={venta_id} no encontrada",
        )
    return venta


def _precargar_nombres_productos(ventas: list[Venta], db: Session) -> dict[int, str]:
    """
    Extrae todos los producto_ids de una lista de ventas y los consulta en una
    sola query — evita N+1 al listar ventas.
    """
    ids = {d.producto_id for v in ventas for d in v.detalles}
    if not ids:
        return {}
    productos = db.query(Producto.id, Producto.nombre).filter(Producto.id.in_(ids)).all()
    return {p.id: p.nombre for p in productos}


# ── Servicio público ──────────────────────────────────────────────────────────

class VentaService:

    # ────────────────────────────────────────────────────────────────────────
    # CREAR VENTA — transacción atómica completa
    # ────────────────────────────────────────────────────────────────────────

    @staticmethod
    def crear_venta(data: VentaCreate, db: Session) -> VentaResponse:
        """
        Flujo atómico en una sola transacción:
        1. Validar cliente (gym member o externo)
        2. Validar productos + stock suficiente (pre-validación sin modificar)
        3. Crear registro Venta
        4. Crear DetalleVenta por cada ítem
        5. Descontar stock vía InventarioService.descontar_stock() (sin commit)
        6. db.commit() — todo persiste junto o rollback total
        """

        # ── 1. Validar cliente ────────────────────────────────────────────────
        nombre_cliente: str
        dni_cliente: str | None = None

        if data.user_id is not None:
            user = db.query(User).filter(User.id == data.user_id).first()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Usuario con id={data.user_id} no encontrado",
                )
            if not user.estado:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El usuario '{user.nombre}' está desactivado",
                )
            nombre_cliente = user.nombre
            dni_cliente = user.dni
        else:
            nombre_cliente = data.cliente_nombre  # type: ignore[assignment]
            dni_cliente = data.cliente_dni

        # ── 2. Validar todos los productos ANTES de modificar nada ───────────
        productos_map: dict[int, Producto] = {}
        for item in data.items:
            p = db.query(Producto).filter(
                Producto.id == item.producto_id,
                Producto.estado == True,  # noqa: E712
            ).first()
            if not p:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Producto con id={item.producto_id} no encontrado o inactivo",
                )
            if p.stock < item.cantidad:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Stock insuficiente para '{p.nombre}'. "
                        f"Disponible: {p.stock} | Solicitado: {item.cantidad}"
                    ),
                )
            productos_map[item.producto_id] = p

        # ── 3. Calcular totales ───────────────────────────────────────────────
        subtotales = {
            item.producto_id: round(
                float(productos_map[item.producto_id].precio) * item.cantidad, 2
            )
            for item in data.items
        }
        total = round(sum(subtotales.values()), 2)

        # ── 4-7. Operaciones en memoria (sin commit aún) ──────────────────────
        try:
            # 4. Crear la venta
            venta = Venta(
                user_id=data.user_id,
                # Para clientes externos guardamos nombre y DNI explícitamente
                # Para gym members dejamos cliente_nombre/dni null (se resuelven desde user)
                cliente_nombre=data.cliente_nombre if data.user_id is None else None,
                cliente_dni=data.cliente_dni if data.user_id is None else None,
                total=total,
                metodo_pago=data.metodo_pago,
                fecha=_ahora_utc(),
            )
            db.add(venta)
            db.flush()   # obtener venta.id para los detalles

            # 5. Crear detalles
            for item in data.items:
                p = productos_map[item.producto_id]
                detalle = DetalleVenta(
                    venta_id=venta.id,
                    producto_id=item.producto_id,
                    cantidad=item.cantidad,
                    precio_unitario=float(p.precio),
                    subtotal=subtotales[item.producto_id],
                )
                db.add(detalle)

            # 6 + 7. Descontar stock + registrar movimiento inventario
            # InventarioService.descontar_stock() NO hace commit — perfecto para aquí
            for item in data.items:
                ok, msg = InventarioService.descontar_stock(
                    producto_id=item.producto_id,
                    cantidad=item.cantidad,
                    referencia=f"VENTA-{venta.id}",
                    db=db,
                )
                if not ok:
                    # Nunca debería llegar aquí (ya validamos arriba),
                    # pero como safety net ante race conditions:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=msg,
                    )

            db.commit()

        except HTTPException:
            db.rollback()
            raise
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error al procesar la venta: {exc}",
            ) from exc

        # Recargar con joinedload para armar el response sin N+1
        venta_cargada = _cargar_venta_con_detalles(venta.id, db)
        nombres = _precargar_nombres_productos([venta_cargada], db)
        return _venta_a_response(venta_cargada, nombres)

    # ────────────────────────────────────────────────────────────────────────
    # CONSULTAS
    # ────────────────────────────────────────────────────────────────────────

    @staticmethod
    def obtener_ventas(db: Session, limit: int = 50) -> VentaListResponse:
        """Lista las ventas más recientes con detalles embebidos (sin N+1)."""
        ventas = (
            db.query(Venta)
            .options(joinedload(Venta.detalles), joinedload(Venta.usuario))
            .order_by(Venta.fecha.desc())
            .limit(limit)
            .all()
        )
        from sqlalchemy import func
        total = db.query(func.count(Venta.id)).scalar()
        nombres = _precargar_nombres_productos(ventas, db)
        return VentaListResponse(
            total=total,
            ventas=[_venta_a_response(v, nombres) for v in ventas],
        )

    @staticmethod
    def obtener_venta(venta_id: int, db: Session) -> VentaResponse:
        venta = _cargar_venta_con_detalles(venta_id, db)
        nombres = _precargar_nombres_productos([venta], db)
        return _venta_a_response(venta, nombres)

    @staticmethod
    def ventas_por_usuario(user_id: int, db: Session) -> VentaListResponse:
        """Historial de compras de un cliente del gym por su user_id."""
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Usuario con id={user_id} no encontrado",
            )
        ventas = (
            db.query(Venta)
            .options(joinedload(Venta.detalles), joinedload(Venta.usuario))
            .filter(Venta.user_id == user_id)
            .order_by(Venta.fecha.desc())
            .all()
        )
        nombres = _precargar_nombres_productos(ventas, db)
        return VentaListResponse(
            total=len(ventas),
            ventas=[_venta_a_response(v, nombres) for v in ventas],
        )

    @staticmethod
    def historial_por_dni(dni: str, db: Session) -> HistorialDNIResponse:
        """
        Devuelve TODAS las ventas asociadas a un DNI, sin importar si el cliente
        está registrado en el gym o no.

        Estrategia:
        - Ventas con cliente_dni == dni  (clientes externos)
        - Ventas con user.dni == dni     (gym members)
        Un JOIN en lugar de dos queries separadas.
        """
        ventas = (
            db.query(Venta)
            .outerjoin(User, Venta.user_id == User.id)
            .options(joinedload(Venta.detalles), joinedload(Venta.usuario))
            .filter(
                or_(
                    Venta.cliente_dni == dni,
                    User.dni == dni,
                )
            )
            .order_by(Venta.fecha.desc())
            .all()
        )

        if not ventas:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No se encontraron compras para el DNI '{dni}'",
            )

        nombres = _precargar_nombres_productos(ventas, db)
        ventas_response = [_venta_a_response(v, nombres) for v in ventas]

        # Resolver nombre del cliente (tomamos el primero encontrado)
        nombre_cliente: str | None = None
        for v in ventas_response:
            if v.cliente_nombre:
                nombre_cliente = v.cliente_nombre
                break

        total_gastado = round(sum(v.total for v in ventas_response), 2)

        return HistorialDNIResponse(
            dni=dni,
            cliente_nombre=nombre_cliente,
            total_compras=len(ventas_response),
            total_gastado=total_gastado,
            ventas=ventas_response,
        )

    @staticmethod
    def buscar_cliente_por_dni(dni: str, db: Session) -> ClienteBusquedaResponse:
        """
        Busca un cliente del gym por DNI.
        Útil para el frontend al abrir el modal de nueva venta — autocompletar datos.
        """
        user = db.query(User).filter(User.dni == dni, User.estado == True).first()  # noqa: E712
        if user:
            return ClienteBusquedaResponse(
                encontrado=True,
                es_miembro_gym=True,
                user_id=user.id,
                nombre=user.nombre,
                dni=user.dni,
                email=user.email,
            )
        return ClienteBusquedaResponse(
            encontrado=False,
            es_miembro_gym=False,
            user_id=None,
            nombre=None,
            dni=dni,
            email=None,
        )
