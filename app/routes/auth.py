# app/routes/auth.py
# Endpoints de autenticación

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.dependencies import AnyAuthRequired, get_current_user
from app.database.connection import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar nuevo cliente",
    description="Crea una cuenta pública con rol **cliente**. Para crear admins usa `POST /admin/usuarios`.",
)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    user = AuthService.register(data, db)
    return RegisterResponse(
        message="Cuenta creada exitosamente",
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Iniciar sesión",
    description="Retorna **access token** (corto plazo) y **refresh token** (largo plazo).",
)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    return AuthService.login(data, db)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Cerrar sesión",
    description=(
        "Invalida el access token actual añadiéndolo a la blacklist.\n\n"
        "- El token queda inutilizable aunque no haya expirado\n"
        "- Enviar `refresh_token` en el body para invalidarlo también\n"
        "- El cliente debe eliminar los tokens almacenados localmente"
    ),
)
def logout(
    request: Request,
    body: LogoutRequest = LogoutRequest(),
    current_user: User = AnyAuthRequired,
):
    """
    El access token se extrae del header Authorization que ya fue validado
    por get_current_user — siempre es válido en este punto.
    """
    raw_token: str = request.headers["Authorization"].split(" ")[1]
    AuthService.logout(raw_token, body.refresh_token)
    return LogoutResponse()


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Renovar access token",
    description="Usa el refresh token para obtener nuevos tokens sin re-login.",
)
def refresh(data: RefreshRequest, db: Session = Depends(get_db)):
    return AuthService.refresh(data.refresh_token, db)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Mi perfil (auth básico)",
    description="Datos del usuario autenticado. Requiere Bearer token.",
)
def me(current_user: User = AnyAuthRequired):
    return UserResponse.model_validate(current_user)
