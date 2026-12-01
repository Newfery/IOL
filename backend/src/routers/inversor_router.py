import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.db.connection import get_db
from src.dtos.inversor_dto import CreateInversorDTO, UpdateInversorDTO, InversorResponseDTO
from src.db.models.inversor_model import Inversor
from src.middlewares.auth_middleware import (
    get_current_inversor,
    require_inversor_owner,
)
from src.schemas.inversor_schema import (
    CreateInversorSchema,
    UpdateInversorSchema,
    VerifyInversorSchema,
)
from src.services.email_service import EmailConfigurationError, EmailDeliveryError
from src.services.inversor_service import InversorService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/inversores", tags=["inversores"])


@router.post("/", status_code=status.HTTP_202_ACCEPTED)
def create_inversor(payload: CreateInversorSchema, db: Session = Depends(get_db)):
    dto = CreateInversorDTO(**payload.model_dump())
    try:
        InversorService(db).start_registration(dto)
    except EmailConfigurationError as exc:
        logger.error("El envío del correo de registro no está configurado")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Falta configurar el correo del servidor. Configurá Gmail en "
                "backend/.env y reiniciá el backend."
            ),
        ) from exc
    except EmailDeliveryError as exc:
        logger.exception("No se pudo enviar el correo con el código de registro")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No se pudo enviar el correo de verificación. Intentá nuevamente más tarde.",
        ) from exc
    return {"message": "Te enviamos un código de verificación a tu correo."}


@router.post("/verify", response_model=InversorResponseDTO, status_code=status.HTTP_201_CREATED)
def verify_inversor(
    payload: VerifyInversorSchema, db: Session = Depends(get_db)
):
    return InversorService(db).verify_registration(payload.email, payload.code)


@router.get("/{inversor_id}", response_model=InversorResponseDTO)
def get_inversor(
    inversor_id: int,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    require_inversor_owner(inversor_id, current)
    result = InversorService(db).get_by_id(inversor_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inversor no encontrado"
        )
    return result


@router.put("/{inversor_id}", response_model=InversorResponseDTO)
def update_inversor(
    inversor_id: int,
    payload: CreateInversorSchema,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    require_inversor_owner(inversor_id, current)
    dto = UpdateInversorDTO(**payload.model_dump())
    result = InversorService(db).update(inversor_id, dto)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inversor no encontrado"
        )
    return result


@router.patch("/{inversor_id}", response_model=InversorResponseDTO)
def patch_inversor(
    inversor_id: int,
    payload: UpdateInversorSchema,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    require_inversor_owner(inversor_id, current)
    dto = UpdateInversorDTO(**payload.model_dump(exclude_unset=True))
    result = InversorService(db).update(inversor_id, dto)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inversor no encontrado"
        )
    return result


@router.patch("/{inversor_id}/perfil", response_model=InversorResponseDTO)
def patch_perfil_riesgo(
    inversor_id: int,
    payload: UpdateInversorSchema,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    require_inversor_owner(inversor_id, current)
    if payload.perfil_riesgo is None or payload.model_fields_set != {"perfil_riesgo"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debe enviarse únicamente perfil_riesgo",
        )
    result = InversorService(db).update(
        inversor_id,
        UpdateInversorDTO(perfil_riesgo=payload.perfil_riesgo),
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inversor no encontrado",
        )
    return result


@router.delete("/{inversor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inversor(
    inversor_id: int,
    db: Session = Depends(get_db),
    current: Inversor = Depends(get_current_inversor),
):
    require_inversor_owner(inversor_id, current)
    deleted = InversorService(db).delete(inversor_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inversor no encontrado"
        )
