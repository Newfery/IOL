import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.db.connection import Base
from src.db.models.cuenta_model import Cuenta
from src.db.models.inversor_model import Inversor
from src.db.models.pending_registration_model import PendingRegistration
from src.dtos.inversor_dto import CreateInversorDTO
from src.services.email_service import EmailDeliveryError
from src.services.inversor_service import InversorService, VERIFICATION_CODE_TTL
from src.utils.errors import ConflictError


class RegistrationVerificationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.dto = CreateInversorDTO(
            nombre="Nuevo inversor",
            email="nuevo@example.com",
            cuit="30123456780",
            perfil_riesgo="moderado",
            password="clave-unica-segura",
        )

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_account_is_created_only_after_valid_email_code(self):
        sent_codes = []
        with patch(
            "src.services.inversor_service.send_verification_email",
            side_effect=lambda email, code: sent_codes.append((email, code)),
        ):
            service = InversorService(self.db)
            service.start_registration(self.dto)

            self.assertEqual(self.db.query(Inversor).count(), 0)
            self.assertEqual(self.db.query(Cuenta).count(), 0)
            self.assertEqual(sent_codes[0][0], self.dto.email)

            incorrect_code = "000000" if sent_codes[0][1] != "000000" else "000001"
            with self.assertRaises(ConflictError):
                service.verify_registration(self.dto.email, incorrect_code)
            self.assertEqual(self.db.query(Inversor).count(), 0)

            result = service.verify_registration(self.dto.email, sent_codes[0][1])

        self.assertEqual(result.email, self.dto.email)
        self.assertEqual(self.db.query(Inversor).count(), 1)
        self.assertEqual(self.db.query(Cuenta).count(), 1)
        self.assertEqual(self.db.query(PendingRegistration).count(), 0)

    def test_expired_code_cannot_create_account(self):
        with patch("src.services.inversor_service.send_verification_email"):
            service = InversorService(self.db)
            service.start_registration(self.dto)
        pending = self.db.get(PendingRegistration, self.dto.email)
        pending.created_at = datetime.now(timezone.utc) - VERIFICATION_CODE_TTL - timedelta(seconds=1)
        self.db.commit()

        with self.assertRaises(ConflictError):
            service.verify_registration(self.dto.email, "123456")

        self.assertEqual(self.db.query(Inversor).count(), 0)
        self.assertIsNone(self.db.get(PendingRegistration, self.dto.email))

    def test_verification_attempt_limit_cannot_be_reset_before_code_expires(self):
        sent_codes = []
        with patch(
            "src.services.inversor_service.send_verification_email",
            side_effect=lambda email, code: sent_codes.append(code),
        ):
            service = InversorService(self.db)
            service.start_registration(self.dto)
            incorrect_code = "000000" if sent_codes[0] != "000000" else "000001"

            for _ in range(5):
                with self.assertRaises(ConflictError):
                    service.verify_registration(self.dto.email, incorrect_code)

            with self.assertRaises(ConflictError):
                service.start_registration(self.dto)

        pending = self.db.get(PendingRegistration, self.dto.email)
        self.assertEqual(pending.attempts, 5)
        self.assertEqual(self.db.query(Inversor).count(), 0)

    def test_email_delivery_failure_does_not_save_pending_registration(self):
        with patch(
            "src.services.inversor_service.send_verification_email",
            side_effect=EmailDeliveryError("SMTP unavailable"),
        ):
            with self.assertRaises(EmailDeliveryError):
                InversorService(self.db).start_registration(self.dto)

        self.assertEqual(self.db.query(Inversor).count(), 0)
        self.assertEqual(self.db.query(PendingRegistration).count(), 0)


if __name__ == "__main__":
    unittest.main()
