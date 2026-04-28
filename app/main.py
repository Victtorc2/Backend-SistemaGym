# app/main.py — v8.0: + Ventas integradas con Inventario

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.connection import Base, engine

# ── CRÍTICO: todos los modelos antes de create_all ────────────────────────────
from app.models import user                   # noqa: F401
from app.models import membresia              # noqa: F401
from app.models import pago                   # noqa: F401
from app.models import asistencia             # noqa: F401
from app.models import producto               # noqa: F401
from app.models import movimiento_inventario  # noqa: F401
from app.models import venta                  # noqa: F401
from app.models import detalle_venta          # noqa: F401

from app.routes import (
    admin, auth, membresias, pagos,
    panel_routes, asistencia_routes,
    inventario_routes,
)
from app.routes import venta_routes

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.APP_NAME,
    description="""
## 🏋️ GymAPI — Sistema completo de gimnasio

| Módulo | Prefix | Descripción |
|--------|--------|-------------|
| Auth | `/auth` | Login, logout, refresh, register |
| Admin | `/admin` | Crear admins, gestionar usuarios |
| Membresías | `/membresias` | CRUD membresías |
| Pagos | `/pagos` | Pagos con activación automática de membresía |
| Panel cliente | `/me` | Perfil, membresía, pagos, QR de acceso |
| Asistencias | `/asistencias` | Control de acceso por QR y manual |
| Inventario | `/productos` `/inventario` | Productos, stock, movimientos |
| **Ventas** | `/ventas` `/clientes` | **Venta de suplementos + historial DNI** |

### Flujo de venta
1. `GET /clientes/search?dni=12345678` → verificar si es miembro del gym
2. `GET /inventario/stock-bajo` → revisar qué productos reponer
3. `POST /ventas` → registrar venta (stock se descuenta automáticamente)
4. `GET /ventas/dni/{dni}` → historial de compras de cualquier cliente
""",
    version="8.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(membresias.router)
app.include_router(pagos.router)
app.include_router(panel_routes.router)
app.include_router(asistencia_routes.router)
app.include_router(inventario_routes.router)
app.include_router(venta_routes.router)          # /ventas + /clientes


@app.get("/", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": "8.0.0"}
