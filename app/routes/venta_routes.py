# app/routes/venta_routes.py
# Endpoints del módulo de ventas + búsqueda de clientes por DNI

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminRequired
from app.database.connection import get_db
from app.models.user import User
from app.schemas.venta import (
    ClienteBusquedaResponse,
    HistorialDNIResponse,
    VentaCreate,
    VentaListResponse,
    VentaResponse,
)
from app.services.venta_service import VentaService

# ── Dos routers para dos prefijos distintos ───────────────────────────────────
ventas_router = APIRouter(prefix="/ventas", tags=["🛒 Ventas"])
clientes_router = APIRouter(prefix="/clientes", tags=["🔍 Búsqueda de Clientes"])


# ══════════════════════════════════════════════════════════════════
# VENTAS
# ══════════════════════════════════════════════════════════════════

@ventas_router.post(
    "",
    response_model=VentaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar venta",
    description=(
        "**Solo admin.** Registra una venta completa en una transacción atómica.\n\n"
        "**Cliente gym:** enviar `user_id`\n\n"
        "**Cliente externo:** enviar `cliente_nombre` + `cliente_dni`\n\n"
        "La operación incluye:\n"
        "- Validar stock de todos los productos antes de modificar nada\n"
        "- Crear la venta y sus detalles\n"
        "- Descontar stock de cada producto\n"
        "- Registrar movimiento de inventario tipo `salida / venta`\n\n"
        "Si cualquier paso falla → **rollback total**."
    ),
)
def crear_venta(
    data: VentaCreate,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return VentaService.crear_venta(data, db)


@ventas_router.get(
    "",
    response_model=VentaListResponse,
    summary="Listar ventas",
    description="**Solo admin.** Lista las ventas más recientes con detalles embebidos.",
)
def listar_ventas(
    limit: int = Query(default=50, ge=1, le=200, description="Máximo de registros"),
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return VentaService.obtener_ventas(db, limit=limit)


@ventas_router.get(
    "/dni/{dni}",
    response_model=HistorialDNIResponse,
    summary="Historial de compras por DNI",
    description=(
        "**Solo admin.** Devuelve TODAS las ventas asociadas a un DNI.\n\n"
        "Busca en:\n"
        "- `ventas.cliente_dni` (clientes externos)\n"
        "- `users.dni` (clientes del gym)\n\n"
        "Retorna el total gastado y lista completa de compras."
    ),
)
def historial_por_dni(
    dni: str,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return VentaService.historial_por_dni(dni, db)


@ventas_router.get(
    "/user/{user_id}",
    response_model=VentaListResponse,
    summary="Ventas de un cliente del gym",
    description="**Solo admin.** Historial de compras de un cliente registrado.",
)
def ventas_por_usuario(
    user_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return VentaService.ventas_por_usuario(user_id, db)


@ventas_router.get(
    "/{venta_id}",
    response_model=VentaResponse,
    summary="Detalle de venta",
    description="**Solo admin.** Muestra una venta específica con todos sus ítems.",
)
def obtener_venta(
    venta_id: int,
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return VentaService.obtener_venta(venta_id, db)


# ══════════════════════════════════════════════════════════════════
# BÚSQUEDA DE CLIENTES  /clientes/search
# ══════════════════════════════════════════════════════════════════

@clientes_router.get(
    "/search",
    response_model=ClienteBusquedaResponse,
    summary="Buscar cliente por DNI",
    description=(
        "Busca si el DNI corresponde a un cliente registrado en el gym.\n\n"
        "**Uso típico:** el cajero escribe el DNI antes de crear una venta — "
        "el frontend autocompletará el `user_id` si es miembro.\n\n"
        "- `encontrado: true` + `es_miembro_gym: true` → usar `user_id` en `POST /ventas`\n"
        "- `encontrado: false` → registrar como cliente externo con nombre + DNI"
    ),
)
def buscar_cliente_por_dni(
    dni: str = Query(..., min_length=1, description="DNI a buscar"),
    _: User = AdminRequired,
    db: Session = Depends(get_db),
):
    return VentaService.buscar_cliente_por_dni(dni, db)


# ── Router combinado que exporta main.py ──────────────────────────────────────
router = APIRouter()
router.include_router(ventas_router)
router.include_router(clientes_router)
