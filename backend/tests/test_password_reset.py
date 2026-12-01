import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.db.connection import Base
from src.db.models.cuenta_model import Cuenta
from src.db.models.inversor_model import Inversor
from src.db.models.password_reset_model import PasswordResetChallenge
from src.services.auth_service import (
    MAX_PASSWORD_RESET_ATTEMPTS,
    PASSWORD_RESET_CODE_TTL,
    PASSWORD_RESET_TOKEN_TTL,
    AuthService,
)
from src.utils.errors import BadRequestError, ConflictError
from src.utils.hash import hash_password, password_fingerprint, verify_password


class PasswordResetTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.email = "inversor@example.com"
        self.old_password = "clave-actual-segura"
        self.inversor = Inversor(
            nombre="Inversor",
            email=self.email,
            cuit="30123456780",
            perfil_riesgo="moderado",
            password_hash=hash_password(self.old_password),
            password_fingerprint=password_fingerprint(self.old_password),
        )
        self.db.add(self.inversor)
        self.db.flush()
        self.db.add(
            Cuenta(
                inversor_id=self.inversor.id,
                numero_comitente="COM-RESET-1",
                saldo_ars=0,
                saldo_usd=0,
            )
        )
        self.db.commit()
        self.sent_codes = []

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def start_reset(self):
        with patch(
            "src.services.auth_service.send_password_reset_email",
            side_effect=lambda email, code: self.sent_codes.append((email, code)),
        ):
            AuthService(self.db).request_password_reset(self.email)
        self.assertEqual(self.sent_codes[0][0], self.email)
        return self.sent_codes[0][1]

    def test_invalid_code_attempts_are_limited(self):
        valid_code = self.start_reset()
        incorrect_code = "000000" if valid_code != "000000" else "000001"
        service = AuthService(self.db)

        for _ in range(MAX_PASSWORD_RESET_ATTEMPTS):
            with self.assertRaises(BadRequestError):
                service.verify_password_reset_code(self.email, incorrect_code)

        challenge = self.db.get(PasswordResetChallenge, self.email)
        self.assertEqual(challenge.attempts, MAX_PASSWORD_RESET_ATTEMPTS)
        with self.assertRaises(BadRequestError):
            service.verify_password_reset_code(self.email, valid_code)

    def test_expired_code_is_removed(self):
        self.start_reset()
        challenge = self.db.get(PasswordResetChallenge, self.email)
        challenge.created_at = (
            datetime.now(timezone.utc) - PASSWORD_RESET_CODE_TTL - timedelta(seconds=1)
        )
        self.db.commit()

        with self.assertRaises(BadRequestError):
            AuthService(self.db).verify_password_reset_code(self.email, self.sent_codes[0][1])

        self.assertIsNone(self.db.get(PasswordResetChallenge, self.email))

    def test_verified_code_changes_password_and_token_is_single_use(self):
        valid_code = self.start_reset()
        service = AuthService(self.db)
        reset_token = service.verify_password_reset_code(self.email, valid_code)

        service.complete_password_reset(reset_token, "clave-nueva-segura")

        updated = self.db.get(Inversor, self.inversor.id)
        self.assertTrue(verify_password("clave-nueva-segura", updated.password_hash))
        self.assertIsNone(self.db.get(PasswordResetChallenge, self.email))
        with self.assertRaises(BadRequestError):
            service.complete_password_reset(reset_token, "otra-clave-segura")

    def test_expired_reset_token_cannot_change_password(self):
        valid_code = self.start_reset()
        service = AuthService(self.db)
        reset_token = service.verify_password_reset_code(self.email, valid_code)
        challenge = self.db.get(PasswordResetChallenge, self.email)
        challenge.verified_at = (
            datetime.now(timezone.utc) - PASSWORD_RESET_TOKEN_TTL - timedelta(seconds=1)
        )
        self.db.commit()

        with self.assertRaises(BadRequestError):
            service.complete_password_reset(reset_token, "clave-nueva-segura")

        self.assertTrue(verify_password(self.old_password, self.inversor.password_hash))
        self.assertIsNone(self.db.get(PasswordResetChallenge, self.email))

    def test_existing_password_cannot_be_reused(self):
        valid_code = self.start_reset()
        service = AuthService(self.db)
        reset_token = service.verify_password_reset_code(self.email, valid_code)

        with self.assertRaises(ConflictError):
            service.complete_password_reset(reset_token, self.old_password)

        service.complete_password_reset(reset_token, "clave-nueva-segura")
        self.assertTrue(
            verify_password(
                "clave-nueva-segura",
                self.db.get(Inversor, self.inversor.id).password_hash,
            )
        )


if __name__ == "__main__":
    unittest.main()
