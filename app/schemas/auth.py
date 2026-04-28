# app/schemas/auth.py
# Contratos de entrada/salida — autenticación y gestión de usuarios

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


# ── Registro público (solo crea clientes) ─────────────────────────────────────

class RegisterRequest(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100, examples=["Juan Pérez"])
    email: EmailStr = Field(..., examples=["juan@gym.com"])
    password: str = Field(..., min_length=8, max_length=128, examples=["Segura123!"])

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("La contraseña debe contener al menos una mayúscula")
        if not any(c.isdigit() for c in v):
            raise ValueError("La contraseña debe contener al menos un número")
        if not any(c.isdigit() for c in v):
            raise ValueError("La contraseña debe contener al menos un número")
        if not any(c in "!@#$%^&*" for c in v):
            raise ValueError("Debe tener un carácter especial")
        return v

    @field_validator("nombre")
    @classmethod
    def nombre_strip(cls, v: str) -> str:
        return v.strip()


# ── Registro por admin (puede asignar cualquier rol) ──────────────────────────

class AdminRegisterRequest(RegisterRequest):
    """
    Solo accesible desde endpoints de admin.
    Permite crear cuentas con rol 'admin' o 'cliente'.
    """
    role: Literal["admin", "cliente"] = Field(
        default="cliente",
        description="Rol de la nueva cuenta. Solo admin puede crear otros admins.",
        examples=["admin"],
    )


# ── Login ─────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: EmailStr = Field(..., examples=["juan@gym.com"])
    password: str = Field(..., examples=["Segura123!"])


# ── Tokens ────────────────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Segundos hasta que expira el access token")


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    """El cliente envía su refresh_token para invalidarlo también."""
    refresh_token: str | None = Field(
        default=None,
        description="Opcional: invalida también el refresh token.",
    )


class LogoutResponse(BaseModel):
    message: str = "Sesión cerrada exitosamente"


# ── Usuario ───────────────────────────────────────────────────────────────────

class UserResponse(BaseModel):
    """Perfil público — nunca exponer password."""
    id: int
    nombre: str
    email: EmailStr
    role: Literal["admin", "cliente"]
    estado: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RegisterResponse(BaseModel):
    message: str
    user: UserResponse
