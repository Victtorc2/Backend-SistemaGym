# app/database/connection.py
# Configuración de SQLAlchemy: engine, sesión y base declarativa

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# ── Engine ────────────────────────────────────────────────────────────────────
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,       # Verifica conexión antes de usarla (evita errores por timeout)
    pool_recycle=3600,        # Recicla conexiones cada hora
    echo=settings.DEBUG,      # Loguea SQL en modo debug
)

# ── Fábrica de sesiones ───────────────────────────────────────────────────────
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
)


# ── Base declarativa para modelos ─────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


# ── Dependencia de FastAPI ─────────────────────────────────────────────────────
def get_db():
    """
    Generador que abre una sesión de BD por request y la cierra al terminar.
    Uso: db: Session = Depends(get_db)
    """
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
