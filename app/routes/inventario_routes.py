# app/routes/inventario_routes.py
# Endpoints del módulo de inventario — solo admin

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminRequired
from app.database.connection import get_db
from app.models.user import User
from app.schemas.movimiento import (
    EntradaInventarioRequest,
    MovimientoListResponse,
    OperacionInventarioResponse,
    SalidaInventarioRequest,
)
from app.schemas.producto import (
    ProductoCreate,
    ProductoListResponse,
    ProductoResponse,
    ProductoUpdate,
)
from app.services.inventario_service import InventarioService

router = APIRouter(tags=["📦 Inventario"])


# ══════════════════════════════════════════════════════════════════
# PRODUCTOS  /productos
# ══════════════════════════════════════════════════════════════════

productos_router = APIRouter(prefix="/productos")


@productos_router.post(
    "",
    response_model=ProductoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear producto",
    description=(
        "**Solo admin.** Registra un nuevo producto en el catálogo.\n\n"
        "Si `stock > 0`, se genera automáticamente un movimiento de tipo "
        "`entrada / inicial` para trazabilidad completa desde el día uno."
    ),
)
def crear_producto(
    data: ProductoCreate,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.crear_producto(data, db)


@productos_router.get(
    "",
    response_model=ProductoListResponse,
    summary="Listar productos",
    description="**Solo admin.** Lista productos con filtros opcionales.",
)
def listar_productos(
    solo_activos: bool = Query(default=True, description="Mostrar solo productos activos"),
    stock_bajo: bool = Query(default=False, description="Filtrar solo los con stock bajo"),
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.listar_productos(db, solo_activos=solo_activos, solo_stock_bajo=stock_bajo)


@productos_router.get(
    "/{producto_id}",
    response_model=ProductoResponse,
    summary="Detalle de producto",
)
def obtener_producto(
    producto_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.obtener_producto(producto_id, db)


@productos_router.put(
    "/{producto_id}",
    response_model=ProductoResponse,
    summary="Actualizar producto",
    description="**Solo admin.** PATCH semántico — solo modifica los campos enviados.",
)
def actualizar_producto(
    producto_id: int,
    data: ProductoUpdate,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.actualizar_producto(producto_id, data, db)


@productos_router.delete(
    "/{producto_id}",
    response_model=ProductoResponse,
    summary="Desactivar producto (baja lógica)",
    description=(
        "**Solo admin.** Desactiva el producto — **no lo elimina de la BD**.\n\n"
        "Los movimientos históricos quedan intactos para auditoría."
    ),
)
def desactivar_producto(
    producto_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.desactivar_producto(producto_id, db)


# ══════════════════════════════════════════════════════════════════
# INVENTARIO  /inventario
# ══════════════════════════════════════════════════════════════════

inventario_router = APIRouter(prefix="/inventario")


@inventario_router.post(
    "/entrada",
    response_model=OperacionInventarioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar entrada de stock",
    description=(
        "**Solo admin.** Registra un ingreso de mercancía.\n\n"
        "Motivos disponibles: `compra`, `devolucion`, `ajuste_positivo`, `inicial`\n\n"
        "La operación es **atómica**: si falla el registro del movimiento, "
        "el stock no se actualiza."
    ),
)
def registrar_entrada(
    body: EntradaInventarioRequest,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.registrar_entrada(
        producto_id=body.producto_id,
        cantidad=body.cantidad,
        motivo=body.motivo,
        referencia=body.referencia,
        db=db,
    )


@inventario_router.post(
    "/salida",
    response_model=OperacionInventarioResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar salida de stock (ajuste manual)",
    description=(
        "**Solo admin.** Registra una salida manual de stock.\n\n"
        "Motivos: `uso_interno`, `merma`, `ajuste_negativo`\n\n"
        "Para salidas por **venta**, usar `POST /ventas` (módulo futuro) "
        "que llama internamente a `InventarioService.descontar_stock()`."
    ),
)
def registrar_salida(
    body: SalidaInventarioRequest,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.registrar_salida(
        producto_id=body.producto_id,
        cantidad=body.cantidad,
        motivo=body.motivo,
        referencia=body.referencia,
        db=db,
    )


@inventario_router.get(
    "/movimientos/{producto_id}",
    response_model=MovimientoListResponse,
    summary="Historial de movimientos de un producto",
    description="**Solo admin.** Lista los últimos movimientos de stock para un producto.",
)
def historial_movimientos(
    producto_id: int,
    limit: int = Query(default=50, ge=1, le=200, description="Máximo de registros"),
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.historial_movimientos(producto_id, db, limit=limit)


@inventario_router.get(
    "/stock-bajo",
    response_model=ProductoListResponse,
    summary="Productos con stock bajo",
    description=(
        "**Solo admin.** Lista los productos activos cuyo stock "
        "está en o por debajo del stock mínimo configurado.\n\n"
        "Ordenados por stock ascendente — los más críticos primero."
    ),
)
def stock_bajo(
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.productos_stock_bajo(db)


@inventario_router.get(
    "/verificar/{producto_id}",
    summary="Verificar disponibilidad de stock",
    description=(
        "Verifica si hay suficiente stock para una cantidad dada.\n\n"
        "Útil para el frontend antes de mostrar el botón de compra."
    ),
)
def verificar_stock(
    producto_id: int,
    cantidad: int = Query(..., gt=0, description="Cantidad a verificar"),
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return InventarioService.verificar_stock_disponible(producto_id, cantidad, db)


# ── Registrar ambos sub-routers en el router principal ────────────────────────
router.include_router(productos_router)
router.include_router(inventario_router)
