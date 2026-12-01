import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config.env import settings
from src.db.models.inversor_model import Inversor
from src.db.models.password_reset_model import PasswordResetChallenge
from src.dtos.auth_dto import AdminTokenDTO, LoginDTO, TokenDTO
from src.repositories.inversor_repository import InversorRepository
from src.repositories.password_reset_repository import PasswordResetRepository
from src.repositories.user_repository import UserRepository
from src.mappers.inversor_mapper import to_inversor_response
from src.mappers.user_mapper import to_user_response
from src.services.email_service import send_password_reset_email
from src.utils.errors import BadRequestError, ConflictError, UnauthorizedError
from src.utils.hash import hash_password, password_fingerprint, verify_password
from src.utils.integrity_errors import is_unique_violation
from src.utils.jwt import create_access_token

PASSWORD_RESET_CODE_TTL = timedelta(minutes=10)
PASSWORD_RESET_RESEND_DELAY = timedelta(seconds=60)
PASSWORD_RESET_TOKEN_TTL = timedelta(minutes=10)
MAX_PASSWORD_RESET_ATTEMPTS = 5


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = InversorRepository(db)
        self.user_repo = UserRepository(db)
        self.password_reset_repo = PasswordResetRepository(db)

    def login(self, dto: LoginDTO) -> TokenDTO:
        inversor = self.repo.get_by_email(dto.email)
        if (
            inversor is None
            or not inversor.password_hash
            or not verify_password(dto.password, inversor.password_hash)
        ):
            raise UnauthorizedError("Invalid credentials")

        token = create_access_token({"sub": str(inversor.id), "email": inversor.email, "role": "inversor"})
        return TokenDTO(token=token, inversor=to_inversor_response(inversor))

    def login_admin(self, dto: LoginDTO) -> AdminTokenDTO:
        user = self.user_repo.find_by_email(dto.email)
        if (
            user is None
            or not user.is_admin
            or not verify_password(dto.password, user.password_hash)
        ):
            raise UnauthorizedError("Invalid credentials")

        token = create_access_token(
            {"sub": str(user.id), "email": user.email, "role": "admin"}
        )
        return AdminTokenDTO(token=token, user=to_user_response(user))

    def request_password_reset(self, email: str) -> None:
        now = datetime.now(timezone.utc)
        self.password_reset_repo.delete_expired_before(
            now - PASSWORD_RESET_TOKEN_TTL
        )
        if self.repo.get_by_email(email) is None:
            return

        pending = self.password_reset_repo.get_by_email(email)
        if pending is not None:
            created_at = self._as_utc(pending.created_at)
            if now - created_at < PASSWORD_RESET_RESEND_DELAY:
                return
            if (
                pending.verified_at is None
                and pending.attempts >= MAX_PASSWORD_RESET_ATTEMPTS
                and now - created_at < PASSWORD_RESET_CODE_TTL
            ):
                return
            if pending.verified_at is not None:
                return

        code = f"{secrets.randbelow(1_000_000):06d}"
        send_password_reset_email(email, code)
        self.password_reset_repo.save(
            PasswordResetChallenge(
                email=email,
                verification_code_hash=self._password_reset_code_hash(email, code),
                reset_token_hash=None,
                attempts=0,
                created_at=now,
                verified_at=None,
            )
        )

    def verify_password_reset_code(self, email: str, code: str) -> str:
        challenge = self.password_reset_repo.get_by_email(email)
        if (
            challenge is None
            or challenge.verification_code_hash is None
            or challenge.verified_at is not None
        ):
            raise BadRequestError("El código es inválido o venció.")

        now = datetime.now(timezone.utc)
        created_at = self._as_utc(challenge.created_at)
        if now - created_at >= PASSWORD_RESET_CODE_TTL:
            self.password_reset_repo.delete(challenge)
            raise BadRequestError("El código es inválido o venció.")
        if challenge.attempts >= MAX_PASSWORD_RESET_ATTEMPTS:
            raise BadRequestError("Se superó el máximo de intentos para este código.")

        expected_hash = challenge.verification_code_hash
        actual_hash = self._password_reset_code_hash(email, code)
        if not hmac.compare_digest(expected_hash, actual_hash):
            challenge.attempts += 1
            self.db.commit()
            raise BadRequestError("El código es inválido o venció.")

        reset_token = secrets.token_urlsafe(32)
        challenge.verification_code_hash = None
        challenge.reset_token_hash = self._password_reset_token_hash(reset_token)
        challenge.verified_at = now
        self.db.commit()
        return reset_token

    def complete_password_reset(self, reset_token: str, new_password: str) -> None:
        token_hash = self._password_reset_token_hash(reset_token)
        challenge = self.password_reset_repo.get_by_token_hash(token_hash)
        if challenge is None or challenge.verified_at is None:
            raise BadRequestError("La autorización para cambiar la contraseña es inválida o venció.")

        verified_at = self._as_utc(challenge.verified_at)
        if datetime.now(timezone.utc) - verified_at >= PASSWORD_RESET_TOKEN_TTL:
            self.password_reset_repo.delete(challenge)
            raise BadRequestError("La autorización para cambiar la contraseña es inválida o venció.")

        inversor = self.repo.get_by_email(challenge.email)
        if inversor is None:
            self.password_reset_repo.delete(challenge)
            raise BadRequestError("La autorización para cambiar la contraseña es inválida o venció.")

        fingerprint = password_fingerprint(new_password)
        if self.repo.get_by_password_fingerprint(fingerprint) is not None:
            raise ConflictError("Esta contraseña ya está en uso.")

        try:
            self.repo.update_password(
                inversor,
                password_hash=hash_password(new_password),
                password_fingerprint=fingerprint,
                commit=False,
            )
            self.password_reset_repo.delete(challenge, commit=False)
            self.db.commit()
            self.db.refresh(inversor)
        except IntegrityError as exc:
            self.db.rollback()
            if is_unique_violation(exc):
                raise ConflictError("Esta contraseña ya está en uso.") from exc
            raise

    @staticmethod
    def _password_reset_code_hash(email: str, code: str) -> str:
        value = f"IOL/password-reset-code/v1:{email}:{code}".encode("utf-8")
        return hmac.new(settings.JWT_SECRET.encode("utf-8"), value, hashlib.sha256).hexdigest()

    @staticmethod
    def _password_reset_token_hash(token: str) -> str:
        value = f"IOL/password-reset-token/v1:{token}".encode("utf-8")
        return hmac.new(settings.JWT_SECRET.encode("utf-8"), value, hashlib.sha256).hexdigest()

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
