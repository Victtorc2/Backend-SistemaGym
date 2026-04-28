# app/services/auth_service.py
# Lógica de negocio de autenticación

from datetime import datetime, timezone

from fastapi import HTTPException, status
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.core.token_blacklist import token_blacklist
from app.models.user import User
from app.schemas.auth import AdminRegisterRequest, LoginRequest, RegisterRequest, TokenResponse


class AuthService:

    # ── Registro público (solo cliente) ──────────────────────────────────────

    @staticmethod
    def register(data: RegisterRequest, db: Session) -> User:
        """Crea un nuevo usuario con rol 'cliente' forzado."""
        existing = db.query(User).filter(User.email == data.email).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ya existe una cuenta con ese email",
            )
        user = User(
            nombre=data.nombre,
            email=data.email,
            password=hash_password(data.password),
            role="cliente",   # forzado — el público no puede elegir rol
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    # ── Registro por admin (cualquier rol) ────────────────────────────────────

    @staticmethod
    def register_by_admin(data: AdminRegisterRequest, db: Session) -> User:
        """
        Crea un usuario con el rol especificado.
        Solo accesible desde endpoints protegidos por admin.
        """
        existing = db.query(User).filter(User.email == data.email).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ya existe una cuenta con ese email",
            )
        user = User(
            nombre=data.nombre,
            email=data.email,
            password=hash_password(data.password),
            role=data.role,   # el admin decide el rol
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    # ── Login ─────────────────────────────────────────────────────────────────

    @staticmethod
    def login(data: LoginRequest, db: Session) -> TokenResponse:
        """Valida credenciales y devuelve access + refresh tokens."""
        user = db.query(User).filter(User.email == data.email).first()

        if not user or not verify_password(data.password, user.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Credenciales incorrectas",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not user.estado:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Cuenta desactivada. Contacta al administrador.",
            )

        from app.core.config import settings
        return TokenResponse(
            access_token=create_access_token(user.id, user.email, user.role),
            refresh_token=create_refresh_token(user.id),
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    # ── Logout ────────────────────────────────────────────────────────────────

    @staticmethod
    def logout(access_token_raw: str, refresh_token_raw: str | None = None) -> None:
        """
        Invalida el access token (y opcionalmente el refresh token) añadiéndolos
        a la blacklist en memoria hasta su expiración natural.

        El access_token_raw viene del header Authorization ya validado por
        get_current_user — siempre es un token decodificable en este punto.
        """
        def _revocar(token: str) -> None:
            try:
                payload = decode_token(token)
                jti: str | None = payload.get("jti")
                exp_ts = payload.get("exp")
                if jti and exp_ts:
                    expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
                    token_blacklist.add(jti, expires_at)
            except JWTError:
                pass   # token ya expirado — no hace falta blacklistear

        _revocar(access_token_raw)

        if refresh_token_raw:
            _revocar(refresh_token_raw)

    # ── Refresh ───────────────────────────────────────────────────────────────

    @staticmethod
    def refresh(refresh_token: str, db: Session) -> TokenResponse:
        """Renueva el access token con rotación del refresh token."""
        invalid_exc = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido o expirado",
        )

        try:
            payload = decode_token(refresh_token)
        except JWTError:
            raise invalid_exc

        if payload.get("type") != "refresh":
            raise invalid_exc

        # Verificar blacklist (el refresh pudo haber sido invalidado en logout)
        jti: str | None = payload.get("jti")
        if jti and token_blacklist.contains(jti):
            raise invalid_exc

        user_id = payload.get("sub")
        if not user_id:
            raise invalid_exc

        user = db.query(User).filter(User.id == int(user_id)).first()
        if not user or not user.estado:
            raise invalid_exc

        from app.core.config import settings
        return TokenResponse(
            access_token=create_access_token(user.id, user.email, user.role),
            refresh_token=create_refresh_token(user.id),
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
