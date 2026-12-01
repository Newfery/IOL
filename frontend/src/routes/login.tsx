import { createFileRoute, Link, Navigate, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import {
  completePasswordReset,
  login,
  requestPasswordReset,
  verifyPasswordResetCode,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";

type RecoveryStep = "login" | "request" | "verify" | "reset" | "complete";

export const Route = createFileRoute("/login")({
  head: () => ({
    meta: [
      { title: "Invertix — Iniciar sesión" },
      { name: "description", content: "Ingresá a tu cuenta de Invertix para ver tu saldo y tus inversiones." },
      { property: "og:title", content: "Invertix — Iniciar sesión" },
      { property: "og:description", content: "Ingresá a tu cuenta de Invertix." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Login,
});

function Login() {
  const { user, ready, signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [recoveryStep, setRecoveryStep] = useState<RecoveryStep>("login");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  if (ready && user) return <Navigate to="/" replace />;

  async function submitLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const session = await login(email.trim(), password);
      signIn(session.inversor);
      navigate({ to: "/", replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo iniciar sesión.");
    } finally {
      setLoading(false);
    }
  }

  async function submitResetRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      await requestPasswordReset(email.trim());
      setRecoveryStep("verify");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo solicitar el código.");
    } finally {
      setLoading(false);
    }
  }

  async function submitCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await verifyPasswordResetCode(email.trim(), code);
      setResetToken(result.reset_token);
      setRecoveryStep("reset");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo verificar el código.");
    } finally {
      setLoading(false);
    }
  }

  async function submitNewPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (newPassword !== confirmPassword) {
      setError("Las contraseñas no coinciden.");
      return;
    }

    setLoading(true);
    try {
      await completePasswordReset(resetToken, newPassword);
      setPassword("");
      setResetToken("");
      setNewPassword("");
      setConfirmPassword("");
      setRecoveryStep("complete");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cambiar la contraseña.");
    } finally {
      setLoading(false);
    }
  }

  function returnToLogin() {
    setRecoveryStep("login");
    setCode("");
    setResetToken("");
    setNewPassword("");
    setConfirmPassword("");
    setError("");
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4 text-foreground">
      <section className="w-full max-w-sm space-y-4 rounded-xl border border-border bg-card p-8">
        <div className="text-center">
          <h1 className="font-display text-3xl font-bold">
            inverti<span className="text-primary">x</span>
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            {recoveryStep === "login"
              ? "Iniciá sesión para continuar"
              : recoveryStep === "request" || recoveryStep === "verify"
                ? "Recuperar contraseña"
                : recoveryStep === "reset"
                  ? "Elegí una nueva contraseña"
                  : "Contraseña actualizada"}
          </p>
        </div>

        {recoveryStep === "login" && (
          <form onSubmit={submitLogin} className="space-y-4">
            <div>
              <label htmlFor="login-email" className="text-xs text-muted-foreground">
                Email
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2"
              />
            </div>
            <div>
              <label htmlFor="login-password" className="text-xs text-muted-foreground">
                Contraseña
              </label>
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2"
              />
              <button
                type="button"
                onClick={() => {
                  setError("");
                  setRecoveryStep("request");
                }}
                className="mt-2 text-sm font-semibold text-primary hover:underline"
              >
                ¿Olvidaste tu contraseña?
              </button>
            </div>
            {error && <p role="alert" className="text-sm text-loss">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-primary py-2 font-semibold text-primary-foreground disabled:opacity-60"
            >
              {loading ? "Ingresando..." : "Ingresar"}
            </button>
            <p className="text-center text-sm text-muted-foreground">
              ¿No tenés cuenta?{" "}
              <Link to="/registro" className="font-semibold text-primary hover:underline">
                Crear cuenta
              </Link>
            </p>
          </form>
        )}

        {recoveryStep === "request" && (
          <form onSubmit={submitResetRequest} className="space-y-4">
            <p className="text-sm text-muted-foreground">
              Ingresá tu correo. Si está asociado a una cuenta, te enviaremos un código.
            </p>
            <div>
              <label htmlFor="reset-email" className="text-xs text-muted-foreground">
                Email
              </label>
              <input
                id="reset-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2"
              />
            </div>
            {error && <p role="alert" className="text-sm text-loss">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-primary py-2 font-semibold text-primary-foreground disabled:opacity-60"
            >
              {loading ? "Enviando código..." : "Enviar código"}
            </button>
            <button
              type="button"
              onClick={returnToLogin}
              className="w-full text-sm text-primary hover:underline"
            >
              Volver a iniciar sesión
            </button>
          </form>
        )}

        {recoveryStep === "verify" && (
          <form onSubmit={submitCode} className="space-y-4">
            <p className="text-sm text-muted-foreground">
              Si el correo está registrado, recibirás un código en <strong>{email.trim()}</strong>.
              Ingresalo para continuar.
            </p>
            <div>
              <label htmlFor="reset-code" className="text-xs text-muted-foreground">
                Código de verificación
              </label>
              <input
                id="reset-code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                minLength={6}
                maxLength={6}
                required
                value={code}
                onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2 text-center tracking-[0.4em]"
              />
            </div>
            {error && <p role="alert" className="text-sm text-loss">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-primary py-2 font-semibold text-primary-foreground disabled:opacity-60"
            >
              {loading ? "Verificando..." : "Verificar código"}
            </button>
            <button
              type="button"
              onClick={() => {
                setRecoveryStep("request");
                setCode("");
                setError("");
              }}
              className="w-full text-sm text-primary hover:underline"
            >
              Cambiar correo
            </button>
          </form>
        )}

        {recoveryStep === "reset" && (
          <form onSubmit={submitNewPassword} className="space-y-4">
            <p className="text-sm text-muted-foreground">
              Código verificado. Elegí y confirmá tu nueva contraseña.
            </p>
            <div>
              <label htmlFor="new-password" className="text-xs text-muted-foreground">
                Nueva contraseña (mínimo 8 caracteres)
              </label>
              <input
                id="new-password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                maxLength={72}
                required
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2"
              />
            </div>
            <div>
              <label htmlFor="confirm-new-password" className="text-xs text-muted-foreground">
                Repetir nueva contraseña
              </label>
              <input
                id="confirm-new-password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                maxLength={72}
                required
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                className="mt-1 w-full rounded-md border border-input bg-background px-3 py-2"
              />
            </div>
            {error && <p role="alert" className="text-sm text-loss">{error}</p>}
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-md bg-primary py-2 font-semibold text-primary-foreground disabled:opacity-60"
            >
              {loading ? "Cambiando contraseña..." : "Guardar nueva contraseña"}
            </button>
          </form>
        )}

        {recoveryStep === "complete" && (
          <div className="space-y-4 text-center">
            <p role="status" className="text-sm text-gain">
              Tu contraseña se actualizó correctamente. Ya podés iniciar sesión.
            </p>
            <button
              type="button"
              onClick={returnToLogin}
              className="w-full rounded-md bg-primary py-2 font-semibold text-primary-foreground"
            >
              Volver a iniciar sesión
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
