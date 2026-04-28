# app/schemas/auth.py
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100, examples=["Juan Pérez"])
    email: EmailStr = Field(..., examples=["juan@gym.com"])
    password: str = Field(..., min_length=8, max_length=128, examples=["Segura123!"])
    dni: str | None = Field(
        default=None, max_length=20,
        description="DNI/documento (opcional). Permite buscar historial de compras.",
        examples=["12345678"],
    )

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("La contraseña debe contener al menos una mayúscula")
        if not any(c.isdigit() for c in v):
            raise ValueError("La contraseña debe contener al menos un número")
        return v

    @field_validator("nombre")
    @classmethod
    def nombre_strip(cls, v: str) -> str:
        return v.strip()


class AdminRegisterRequest(RegisterRequest):
    """Solo admin puede usar esto. Permite asignar cualquier rol."""
    role: Literal["admin", "cliente"] = Field(default="cliente", examples=["admin"])


class LoginRequest(BaseModel):
    email: EmailStr = Field(..., examples=["juan@gym.com"])
    password: str = Field(..., examples=["Segura123!"])


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Segundos hasta que expira el access token")


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None)


class LogoutResponse(BaseModel):
    message: str = "Sesión cerrada exitosamente"


class UserResponse(BaseModel):
    id: int
    nombre: str
    email: EmailStr
    dni: str | None
    role: Literal["admin", "cliente"]
    estado: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class RegisterResponse(BaseModel):
    message: str
    user: UserResponse
