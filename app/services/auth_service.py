# app/services/auth_service.py
from datetime import datetime, timezone

from fastapi import HTTPException, status
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token, create_refresh_token,
    decode_token, hash_password, verify_password,
)
from app.core.token_blacklist import token_blacklist
from app.models.user import User
from app.schemas.auth import AdminRegisterRequest, LoginRequest, RegisterRequest, TokenResponse


class AuthService:

    @staticmethod
    def register(data: RegisterRequest, db: Session) -> User:
        existing = db.query(User).filter(User.email == data.email).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail="Ya existe una cuenta con ese email")
        # Verificar DNI único si se provee
        if data.dni:
            dup = db.query(User).filter(User.dni == data.dni).first()
            if dup:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                    detail="Ya existe una cuenta con ese DNI")
        user = User(nombre=data.nombre, email=data.email,
                    password=hash_password(data.password), role="cliente", dni=data.dni)
        db.add(user); db.commit(); db.refresh(user)
        return user

    @staticmethod
    def register_by_admin(data: AdminRegisterRequest, db: Session) -> User:
        existing = db.query(User).filter(User.email == data.email).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail="Ya existe una cuenta con ese email")
        if data.dni:
            dup = db.query(User).filter(User.dni == data.dni).first()
            if dup:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                    detail="Ya existe una cuenta con ese DNI")
        user = User(nombre=data.nombre, email=data.email,
                    password=hash_password(data.password),
                    role=data.role, dni=data.dni)
        db.add(user); db.commit(); db.refresh(user)
        return user

    @staticmethod
    def login(data: LoginRequest, db: Session) -> TokenResponse:
        user = db.query(User).filter(User.email == data.email).first()
        if not user or not verify_password(data.password, user.password):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="Credenciales incorrectas",
                                headers={"WWW-Authenticate": "Bearer"})
        if not user.estado:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                detail="Cuenta desactivada.")
        from app.core.config import settings
        return TokenResponse(
            access_token=create_access_token(user.id, user.email, user.role),
            refresh_token=create_refresh_token(user.id),
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    @staticmethod
    def logout(access_token_raw: str, refresh_token_raw: str | None = None) -> None:
        def _revocar(token: str) -> None:
            try:
                payload = decode_token(token)
                jti = payload.get("jti"); exp_ts = payload.get("exp")
                if jti and exp_ts:
                    token_blacklist.add(jti, datetime.fromtimestamp(exp_ts, tz=timezone.utc))
            except JWTError:
                pass
        _revocar(access_token_raw)
        if refresh_token_raw:
            _revocar(refresh_token_raw)

    @staticmethod
    def refresh(refresh_token: str, db: Session) -> TokenResponse:
        invalid_exc = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                                    detail="Refresh token inválido o expirado")
        try:
            payload = decode_token(refresh_token)
        except JWTError:
            raise invalid_exc
        if payload.get("type") != "refresh":
            raise invalid_exc
        jti = payload.get("jti")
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
