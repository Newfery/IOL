import logging

from fastapi import APIRouter, Depends
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.db.connection import get_db
from src.dtos.auth_dto import AdminTokenDTO, LoginDTO, TokenDTO
from src.schemas.auth_schema import (
    AdminTokenSchema,
    LoginSchema,
    PasswordResetCodeSchema,
    PasswordResetCompleteSchema,
    PasswordResetRequestSchema,
    PasswordResetTokenSchema,
    TokenSchema,
)
from src.services.auth_service import AuthService
from src.services.email_service import EmailConfigurationError, EmailDeliveryError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenSchema)
def login(payload: LoginSchema, db: Session = Depends(get_db)):
    dto = LoginDTO(**payload.model_dump())
    token: TokenDTO = AuthService(db).login(dto)
    return TokenSchema(**token.model_dump())


@router.post("/admin/login", response_model=AdminTokenSchema)
def admin_login(payload: LoginSchema, db: Session = Depends(get_db)):
    dto = LoginDTO(**payload.model_dump())
    token: AdminTokenDTO = AuthService(db).login_admin(dto)
    return AdminTokenSchema(**token.model_dump())


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
def request_password_reset(
    payload: PasswordResetRequestSchema, db: Session = Depends(get_db)
):
    try:
        AuthService(db).request_password_reset(str(payload.email))
    except EmailConfigurationError as exc:
        logger.error("El envío del correo de recuperación no está configurado")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Falta configurar el correo del servidor. Configurá Gmail en "
                "backend/.env y reiniciá el backend."
            ),
        ) from exc
    except EmailDeliveryError as exc:
        logger.exception("No se pudo enviar el correo de recuperación")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo enviar el correo. Intentá nuevamente más tarde.",
        ) from exc
    return {
        "message": (
            "Si el correo está asociado a una cuenta, recibirás instrucciones "
            "para restablecer la contraseña."
        )
    }


@router.post(
    "/password-reset/verify",
    response_model=PasswordResetTokenSchema,
)
def verify_password_reset_code(
    payload: PasswordResetCodeSchema, db: Session = Depends(get_db)
):
    reset_token = AuthService(db).verify_password_reset_code(
        str(payload.email), payload.code
    )
    return PasswordResetTokenSchema(reset_token=reset_token)


@router.post("/password-reset/complete")
def complete_password_reset(
    payload: PasswordResetCompleteSchema, db: Session = Depends(get_db)
):
    AuthService(db).complete_password_reset(
        payload.reset_token, payload.new_password
    )
    return {"message": "La contraseña se actualizó correctamente."}
