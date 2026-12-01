import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import NoReturn

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config.env import settings
from src.db.models.inversor_model import Inversor
from src.db.models.pending_registration_model import PendingRegistration
from src.dtos.inversor_dto import CreateInversorDTO, UpdateInversorDTO, InversorResponseDTO
from src.mappers.inversor_mapper import to_inversor_response
from src.repositories.inversor_repository import InversorRepository
from src.repositories.pending_registration_repository import PendingRegistrationRepository
from src.services.email_service import send_verification_email
from src.utils.errors import ConflictError
from src.utils.hash import hash_password, password_fingerprint
from src.utils.integrity_errors import is_unique_violation

VERIFICATION_CODE_TTL = timedelta(minutes=10)
VERIFICATION_RESEND_DELAY = timedelta(seconds=60)
MAX_VERIFICATION_ATTEMPTS = 5


class InversorService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = InversorRepository(db)
        self.pending_repo = PendingRegistrationRepository(db)

    def create(self, dto: CreateInversorDTO) -> InversorResponseDTO:
        fingerprint = password_fingerprint(dto.password)
        self._validate_available_registration(dto.email, dto.cuit, fingerprint)
        inversor = self._create_with_credentials(
            dto.nombre,
            dto.email,
            dto.cuit,
            dto.perfil_riesgo,
            hash_password(dto.password),
            fingerprint,
        )
        return to_inversor_response(inversor)

    def start_registration(self, dto: CreateInversorDTO) -> None:
        fingerprint = password_fingerprint(dto.password)
        self._validate_available_registration(dto.email, dto.cuit, fingerprint)

        now = datetime.now(timezone.utc)
        self.pending_repo.delete_expired_before(now - VERIFICATION_CODE_TTL)
        pending = self.pending_repo.get_by_email(dto.email)
        if pending is not None:
            created_at = pending.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            if (
                pending.attempts >= MAX_VERIFICATION_ATTEMPTS
                and now - created_at < VERIFICATION_CODE_TTL
            ):
                raise ConflictError(
                    "Se superó el máximo de intentos. Volvé a intentarlo cuando venza el código."
                )
            if now - created_at < VERIFICATION_RESEND_DELAY:
                raise ConflictError(
                    "Ya enviamos un código recientemente. Esperá un minuto para pedir otro."
                )

        code = f"{secrets.randbelow(1_000_000):06d}"
        send_verification_email(dto.email, code)
        pending_registration = PendingRegistration(
            email=dto.email,
            nombre=dto.nombre,
            cuit=dto.cuit,
            perfil_riesgo=dto.perfil_riesgo,
            password_hash=hash_password(dto.password),
            password_fingerprint=fingerprint,
            verification_code_hash=self._verification_code_hash(dto.email, code),
            attempts=0,
            created_at=now,
        )
        self.pending_repo.save(pending_registration)

    def verify_registration(self, email: str, code: str) -> InversorResponseDTO:
        pending = self.pending_repo.get_by_email(email)
        if pending is None:
            raise ConflictError("No hay una verificación pendiente para este correo.")

        created_at = pending.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if now - created_at >= VERIFICATION_CODE_TTL:
            self.pending_repo.delete(pending)
            raise ConflictError("El código venció. Volvé a registrarte para recibir otro.")

        if pending.attempts >= MAX_VERIFICATION_ATTEMPTS:
            raise ConflictError(
                "Se superó el máximo de intentos. Volvé a intentarlo cuando venza el código."
            )

        expected_hash = pending.verification_code_hash
        actual_hash = self._verification_code_hash(email, code)
        if not hmac.compare_digest(expected_hash, actual_hash):
            pending.attempts += 1
            self.db.commit()
            raise ConflictError("El código de verificación es incorrecto.")

        self._validate_available_registration(
            pending.email, pending.cuit, pending.password_fingerprint
        )
        try:
            inversor = self.repo.create(
                nombre=pending.nombre,
                email=pending.email,
                cuit=pending.cuit,
                perfil_riesgo=pending.perfil_riesgo,
                password_hash=pending.password_hash,
                password_fingerprint=pending.password_fingerprint,
                commit=False,
            )
            self.db.delete(pending)
            self.db.commit()
            self.db.refresh(inversor)
        except IntegrityError as exc:
            self.db.rollback()
            self._raise_registration_conflict(exc, pending.password_fingerprint)

        return to_inversor_response(inversor)

    def _validate_available_registration(
        self, email: str, cuit: str, fingerprint: str
    ) -> None:
        if self.repo.get_by_email(email) is not None:
            raise ConflictError("Este email ya está en uso")
        if self.repo.get_by_cuit(cuit) is not None:
            raise ConflictError("Este CUIT ya está en uso")
        if self.repo.get_by_password_fingerprint(fingerprint) is not None:
            raise ConflictError("Esta contraseña ya está en uso")

    def _create_with_credentials(
        self,
        nombre: str,
        email: str,
        cuit: str,
        perfil_riesgo: str,
        password_hash: str,
        fingerprint: str,
    ) -> Inversor:
        try:
            return self.repo.create(
                nombre=nombre,
                email=email,
                cuit=cuit,
                perfil_riesgo=perfil_riesgo,
                password_hash=password_hash,
                password_fingerprint=fingerprint,
            )
        except IntegrityError as exc:
            self.db.rollback()
            self._raise_registration_conflict(exc, fingerprint)

    def _raise_registration_conflict(
        self, exc: IntegrityError, fingerprint: str
    ) -> NoReturn:
        if is_unique_violation(exc):
            if self.repo.get_by_password_fingerprint(fingerprint) is not None:
                raise ConflictError("Esta contraseña ya está en uso") from exc
            raise ConflictError("El email o CUIT ya está en uso") from exc
        raise exc

    @staticmethod
    def _verification_code_hash(email: str, code: str) -> str:
        key = settings.JWT_SECRET.encode("utf-8")
        value = f"IOL/registration-verification/v1:{email}:{code}".encode("utf-8")
        return hmac.new(key, value, hashlib.sha256).hexdigest()

    def get_by_id(self, inversor_id: int) -> InversorResponseDTO | None:
        inversor = self.repo.get_by_id(inversor_id)
        if inversor is None:
            return None
        return to_inversor_response(inversor)

    def get_by_email(self, email: str) -> InversorResponseDTO | None:
        inversor = self.repo.get_by_email(email)
        if inversor is None:
            return None
        return to_inversor_response(inversor)

    def update(self, inversor_id: int, dto: UpdateInversorDTO) -> InversorResponseDTO | None:
        inversor = self.repo.get_by_id(inversor_id)
        if inversor is None:
            return None

        for campo in ("nombre", "email", "cuit", "perfil_riesgo"):
            valor = getattr(dto, campo)
            if valor is not None:
                setattr(inversor, campo, valor)

        try:
            updated = self.repo.update(inversor)
        except IntegrityError as exc:
            self.repo.db.rollback()
            if is_unique_violation(exc):
                raise ConflictError("El email o CUIT ya está en uso") from exc
            raise
        return to_inversor_response(updated)

    def delete(self, inversor_id: int) -> bool:
        inversor = self.repo.get_by_id(inversor_id)
        if inversor is None:
            return False

        self.repo.delete(inversor)
        return True