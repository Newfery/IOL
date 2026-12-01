from html import escape
import smtplib
from email.message import EmailMessage

from src.config.env import settings


class EmailDeliveryError(Exception):
    pass


class EmailConfigurationError(EmailDeliveryError):
    pass


def send_verification_email(email: str, code: str) -> None:
    _send_code_email(
        email=email,
        code=code,
        subject="Tu código de verificación de Invertix",
        heading="Verificá tu correo",
        introduction="Usá este código para terminar de crear tu cuenta:",
        expiry="El código vence en 10 minutos y solo puede usarse una vez.",
        warning="No lo compartas con nadie. Invertix nunca te lo va a pedir por teléfono.",
        footer=(
            "Recibiste este correo porque se solicitó un código para crear una cuenta. "
            "Si no fuiste vos, podés ignorar este mensaje."
        ),
    )


def send_password_reset_email(email: str, code: str) -> None:
    _send_code_email(
        email=email,
        code=code,
        subject="Código para restablecer tu contraseña de Invertix",
        heading="Restablecé tu contraseña",
        introduction="Ingresá este código para verificar tu correo:",
        expiry="El código vence en 10 minutos y solo puede usarse una vez.",
        warning="No compartas este código. Invertix nunca te pedirá tu contraseña por correo.",
        footer=(
            "Se solicitó restablecer la contraseña de una cuenta de Invertix. "
            "Si no fuiste vos, podés ignorar este mensaje."
        ),
    )


def _send_code_email(
    email: str,
    code: str,
    subject: str,
    heading: str,
    introduction: str,
    expiry: str,
    warning: str,
    footer: str,
) -> None:
    if not settings.SMTP_HOST or not settings.EMAIL_FROM:
        raise EmailConfigurationError(
            "SMTP_HOST y EMAIL_FROM deben configurarse para enviar códigos."
        )
    if bool(settings.SMTP_USERNAME) != bool(settings.SMTP_PASSWORD):
        raise EmailConfigurationError(
            "SMTP_USERNAME y SMTP_PASSWORD deben configurarse juntos."
        )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.EMAIL_FROM
    message["To"] = email
    message.set_content(
        f"{heading}\n\n"
        f"{introduction}\n\n"
        f"Tu código de verificación es: {code}\n\n"
        f"{expiry}\n\n"
        f"{warning}\n\n"
        f"{footer}"
    )
    message.add_alternative(
        f"""\
<!doctype html>
<html lang="es">
  <body style="margin:0;padding:0;background-color:#f2f6f7;color:#17212b;font-family:Arial,Helvetica,sans-serif;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f2f6f7;padding:32px 12px;">
      <tr>
        <td align="center">
          <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #dce5e7;border-radius:12px;">
            <tr>
              <td style="padding:32px 36px 28px;">
                <p style="margin:0 0 24px;text-align:center;font-size:26px;font-weight:700;letter-spacing:-1px;color:#17212b;">
                  inverti<span style="color:#00cfa5;">x</span>
                </p>
                <h1 style="margin:0 0 12px;font-size:23px;line-height:1.35;font-weight:600;color:#17212b;">
                  {escape(heading)}
                </h1>
                <p style="margin:0 0 22px;font-size:16px;line-height:1.6;color:#41515b;">
                  {escape(introduction)}
                </p>
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#effbf7;border:1px solid #bcefe0;border-radius:8px;">
                  <tr>
                    <td align="center" style="padding:20px 12px;font-size:32px;line-height:1.3;font-weight:700;letter-spacing:9px;color:#087e67;">
                      {escape(code)}
                    </td>
                  </tr>
                </table>
                <p style="margin:22px 0 12px;font-size:15px;line-height:1.6;color:#41515b;">
                  {escape(expiry)}
                </p>
                <p style="margin:0;font-size:14px;line-height:1.6;color:#41515b;">
                  <strong style="color:#17212b;">{escape(warning)}</strong>
                </p>
              </td>
            </tr>
            <tr>
              <td style="padding:18px 36px;border-top:1px solid #e4ebed;font-size:13px;line-height:1.6;color:#687780;">
                {escape(footer)}
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>
""",
        subtype="html",
    )

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
            if settings.SMTP_USE_TLS:
                smtp.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(message)
    except (OSError, ValueError, smtplib.SMTPException) as exc:
        raise EmailDeliveryError("No se pudo entregar el correo.") from exc
