
# Verificación de correo para crear cuentas

El registro solicita un código de 6 dígitos por correo y solo crea la cuenta después de validarlo. El código vence a los 10 minutos y permite hasta 5 intentos.

El envío está preparado para Gmail por SMTP. Creá una casilla dedicada para la app, activá la verificación en dos pasos y generá una contraseña de aplicación de Google. Guardá la dirección y esa contraseña en `backend/.env` siguiendo `backend/.env.example`; no compartas ni subas la contraseña al repositorio. Aplicá la migración `backend/src/db/migrations/017_pending_registration.sql` a otras bases antes de desplegar esta versión.
