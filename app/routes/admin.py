# app/routes/admin.py
# Rutas exclusivas para administradores

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import AdminRequired, require_role
from app.database.connection import get_db
from app.models.user import User
from app.schemas.auth import AdminRegisterRequest, RegisterResponse, UserResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get(
    "/test",
    summary="Endpoint de prueba — solo admin",
)
def admin_test(current_user: User = AdminRequired):
    return {
        "message": f"✅ Hola {current_user.nombre}, tienes acceso de administrador.",
        "user_id": current_user.id,
        "role": current_user.role,
    }


@router.post(
    "/usuarios",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Crear usuario (admin o cliente)",
    description=(
        "**Solo admin.** Crea una cuenta con el rol especificado.\n\n"
        "- `role: 'cliente'` → cuenta de cliente normal\n"
        "- `role: 'admin'`  → cuenta con permisos de administrador\n\n"
        "A diferencia de `POST /auth/register`, aquí el admin puede "
        "elegir el rol libremente."
    ),
)
def crear_usuario(
    data: AdminRegisterRequest,
    current_user: User = AdminRequired,
    db: Session = Depends(get_db),
):
    user = AuthService.register_by_admin(data, db)
    rol_label = "administrador" if data.role == "admin" else "cliente"
    return RegisterResponse(
        message=f"Cuenta de {rol_label} creada exitosamente",
        user=UserResponse.model_validate(user),
    )


@router.get(
    "/usuarios",
    response_model=list[UserResponse],
    summary="Listar todos los usuarios",
)
def list_users(
    current_user: User = AdminRequired,
    db: Session = Depends(get_db),
):
    """Lista todos los usuarios ordenados por fecha de registro (más recientes primero)."""
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [UserResponse.model_validate(u) for u in users]


@router.patch(
    "/usuarios/{user_id}/estado",
    response_model=UserResponse,
    summary="Activar / desactivar usuario",
)
def toggle_user_status(
    user_id: int,
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    """Alterna el estado activo/inactivo de un usuario."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado",
        )
    user.estado = not user.estado
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)
