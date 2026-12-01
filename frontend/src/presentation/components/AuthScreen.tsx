import { FormEvent, useState } from "react";
import { Lock, LogIn, UserPlus } from "lucide-react";
import type { LoginInput, RegisterInput } from "../../domain/models";
import { AgentRobot } from "./AgentRobot";
import { ThemeToggle } from "./ThemeToggle";

interface AuthScreenProps {
  externalError?: string | null;
  onLogin: (input: LoginInput) => Promise<unknown>;
  onRegister: (input: RegisterInput) => Promise<unknown>;
}

export function AuthScreen({ externalError, onLogin, onRegister }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [identifier, setIdentifier] = useState("");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const displayedError = error ?? externalError ?? null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await onLogin({ identifier, password });
      } else {
        await onRegister({ email, username, password });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur d'authentification");
    } finally {
      setSubmitting(false);
    }
  };

  const switchMode = (next: "login" | "register") => {
    setMode(next);
    setError(null);
    setPassword("");
  };

  return (
    <div className="auth-page">
      <div className="auth-theme">
        <ThemeToggle />
      </div>

      <div className="card auth-card">
        <div className="auth-head">
          <AgentRobot size={120} active={submitting} />
          <h2 className="brand">LangChain AI Agent Studio</h2>
          <p className="muted" style={{ margin: "4px 0 0", fontSize: 13.5 }}>
            Connectez-vous pour gérer et tester vos agents Gemini en toute sécurité.
          </p>
        </div>

        <div className="tabs auth-tabs" role="tablist">
          <button
            type="button"
            className="tab"
            role="tab"
            aria-selected={mode === "login"}
            onClick={() => switchMode("login")}
          >
            <LogIn size={15} /> Connexion
          </button>
          <button
            type="button"
            className="tab"
            role="tab"
            aria-selected={mode === "register"}
            onClick={() => switchMode("register")}
          >
            <UserPlus size={15} /> Créer un compte
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          {mode === "login" ? (
            <div className="field">
              <label htmlFor="auth-identifier">Email ou nom d'utilisateur</label>
              <input
                id="auth-identifier"
                className="input"
                type="text"
                autoComplete="username"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="alice@example.com ou alice"
                required
              />
            </div>
          ) : (
            <>
              <div className="field">
                <label htmlFor="auth-email">Adresse email</label>
                <input
                  id="auth-email"
                  className="input"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="alice@example.com"
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="auth-username">Nom d'utilisateur</label>
                <input
                  id="auth-username"
                  className="input"
                  type="text"
                  autoComplete="username"
                  minLength={2}
                  maxLength={60}
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="alice"
                  required
                />
              </div>
            </>
          )}

          <div className="field">
            <label htmlFor="auth-password">Mot de passe</label>
            <input
              id="auth-password"
              className="input"
              type="password"
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              minLength={mode === "register" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "8 caractères minimum" : "Votre mot de passe"}
              required
            />
          </div>

          {displayedError && (
            <p className="error" role="alert" style={{ marginBottom: 14 }}>
              {displayedError}
            </p>
          )}

          <button className="btn btn-primary" type="submit" disabled={submitting} style={{ width: "100%" }}>
            <Lock size={15} />
            {submitting
              ? "Vérification..."
              : mode === "login"
                ? "Se connecter"
                : "Créer mon compte"}
          </button>
        </form>
      </div>
    </div>
  );
}
