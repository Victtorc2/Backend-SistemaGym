# app/core/dependencies.py
# Dependencias reutilizables de FastAPI — autenticación y autorización

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.core.token_blacklist import token_blacklist
from app.database.connection import get_db
from app.models.user import User

bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Dependencia principal de autenticación.
    1. Extrae Bearer token
    2. Decodifica y valida firma/expiración
    3. Verifica que el token NO esté en la blacklist (logout)
    4. Busca el usuario en BD
    5. Verifica cuenta activa
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o expirado",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_token(credentials.credentials)

        if payload.get("type") != "access":
            raise credentials_exception

        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception

        # ── Verificar blacklist (logout) ──────────────────────────────────────
        jti: str | None = payload.get("jti")
        if jti and token_blacklist.contains(jti):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sesión cerrada. Inicia sesión nuevamente.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None:
        raise credentials_exception

    if not user.estado:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Cuenta desactivada. Contacta al administrador.",
        )

    return user


def require_role(*roles: str):
    """
    Factory de dependencias para proteger rutas por rol.
    Uso:  Depends(require_role("admin"))
          Depends(require_role("admin", "cliente"))
    """
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso denegado. Se requiere rol: {' o '.join(roles)}",
            )
        return current_user
    return role_checker


# ── Shortcuts ─────────────────────────────────────────────────────────────────
AdminRequired   = Depends(require_role("admin"))
ClienteRequired = Depends(require_role("cliente"))
AnyAuthRequired = Depends(get_current_user)
