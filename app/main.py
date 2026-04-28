# app/main.py — v6.0: Auth + Membresías + Pagos + Panel + Asistencias

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.connection import Base, engine

# ── CRÍTICO: todos los modelos antes de create_all ────────────────────────────
from app.models import user        # noqa: F401 — sin FK
from app.models import membresia   # noqa: F401 — FK → users
from app.models import pago        # noqa: F401 — FK → users, membresias
from app.models import asistencia  # noqa: F401 — FK → users

from app.routes import admin, auth, membresias, pagos, panel_routes, asistencia_routes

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
| Pagos | `/pagos` | Pagos con activación automática |
| Panel cliente | `/me` | Perfil, membresía, pagos, QR |
| **Asistencias** | `/asistencias` | **Control de acceso por QR y manual** |

### Flujo de control de acceso
1. Cliente genera QR: `GET /me/qr`
2. Staff escanea QR en recepción: `POST /asistencias/qr`
3. Sistema valida membresía y registra ingreso
4. Admin ve ingresos del día: `GET /asistencias/hoy`

### Formato QR
```
GYM::{user_id}::{email}::{firma_hmac_24hex}
```
""",
    version="6.0.0",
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


@app.get("/", tags=["Health"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": "6.0.0"}
