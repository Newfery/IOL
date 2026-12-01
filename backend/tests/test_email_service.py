import unittest
from unittest.mock import patch

from src.config.env import settings
from src.services.email_service import (
    EmailConfigurationError,
    send_verification_email,
)


class EmailServiceTests(unittest.TestCase):
    def test_missing_smtp_configuration_raises_explicit_error(self):
        with patch.multiple(
            settings,
            SMTP_HOST=None,
            EMAIL_FROM=None,
            SMTP_USERNAME=None,
            SMTP_PASSWORD=None,
        ):
            with self.assertRaises(EmailConfigurationError):
                send_verification_email("user@example.test", "031842")

    def test_verification_email_has_branded_html_and_plain_text(self):
        with (
            patch.multiple(
                settings,
                SMTP_HOST="smtp.example.test",
                SMTP_PORT=587,
                SMTP_USERNAME="mailer",
                SMTP_PASSWORD="secret",
                SMTP_USE_TLS=True,
                EMAIL_FROM="Invertix <no-reply@example.test>",
            ),
            patch("src.services.email_service.smtplib.SMTP") as smtp_factory,
        ):
            smtp = smtp_factory.return_value.__enter__.return_value
            send_verification_email("user@example.test", "031842")

        message = smtp.send_message.call_args.args[0]
        self.assertIn("031842", message.get_body(preferencelist=("plain",)).get_content())
        html = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("inverti<span", html)
        self.assertIn("#00cfa5", html)
        self.assertIn("031842", html)
        self.assertIn("10 minutos", html)
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with("mailer", "secret")


if __name__ == "__main__":
    unittest.main()
