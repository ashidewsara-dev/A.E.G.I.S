import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { API_BASE_URL, JSON_HEADERS, apiFetch, deviceId, getToken, setToken, setUnauthorizedHandler, type User } from "../api";

type Phase = "loading" | "offline" | "login" | "register" | "ready";

type Props = {
  children: (session: { user: User; signOut: () => void }) => ReactNode;
};

const LOCAL_USER: User = { id: 0, email: "", display_name: "Local" };

/** Shows the sign-in screen until the person has an account and is signed in. */
export default function AuthGate({ children }: Props) {
  const [phase, setPhase] = useState<Phase>("loading");
  const [user, setUser] = useState<User | null>(null);
  const [authRequired, setAuthRequired] = useState(true);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const start = useCallback(async () => {
    setPhase("loading");
    setError("");
    try {
      const status = await (await fetch(`${API_BASE_URL}/api/auth/status`)).json();
      setAuthRequired(status.auth_required !== false);
      if (status.auth_required === false) {
        setUser(LOCAL_USER);
        setPhase("ready");
        return;
      }
      if (getToken()) {
        const response = await apiFetch("/api/auth/me");
        if (response.ok) {
          setUser((await response.json()).user);
          setPhase("ready");
          return;
        }
        setToken(null);
      }
      setPhase(status.has_users ? "login" : "register");
    } catch {
      setPhase("offline");
    }
  }, []);

  useEffect(() => {
    void start();
  }, [start]);

  const signOut = useCallback((message = "") => {
    void apiFetch("/api/auth/logout", { method: "POST" }).catch(() => undefined);
    setToken(null);
    try {
      localStorage.removeItem("aegis_conversation_id");
    } catch {
      /* ignore */
    }
    setUser(null);
    setPassword("");
    setError(message);
    setPhase("login");
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setToken(null);
      setUser(null);
      setError("Your session ended. Please sign in again.");
      setPhase("login");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/api/auth/${phase === "register" ? "register" : "login"}`, {
        method: "POST",
        headers: JSON_HEADERS,
        body: JSON.stringify({
          email,
          password,
          display_name: name,
          device_id: deviceId(),
          device_name: "Laptop (browser)",
          device_type: "laptop",
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        setError(typeof data.detail === "string" ? data.detail : "Could not sign in.");
        return;
      }
      setToken(data.token);
      setUser(data.user);
      setPassword("");
      setPhase("ready");
    } catch {
      setError("Cannot reach the A.E.G.I.S. backend.");
    } finally {
      setBusy(false);
    }
  };

  if (phase === "ready" && user) {
    return <>{children({ user, signOut: authRequired ? () => signOut() : () => undefined })}</>;
  }

  return (
    <main className="auth">
      <form className="panel auth-card" onSubmit={submit}>
        <img src="/logo.svg" alt="" />
        <h1>A.E.G.I.S.</h1>
        {phase === "loading" && <p className="muted">Connecting...</p>}
        {phase === "offline" && (
          <>
            <p>I cannot reach my backend. Start it with <b>start-backend.ps1</b>, then try again.</p>
            <button type="button" onClick={() => void start()}>Try again</button>
          </>
        )}
        {(phase === "login" || phase === "register") && (
          <>
            <p className="muted">
              {phase === "register"
                ? "Create your account. It stays on this computer."
                : "Sign in to continue."}
            </p>
            {phase === "register" && (
              <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Your name" aria-label="Your name" maxLength={60} autoComplete="name" />
            )}
            <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="Email" aria-label="Email" required autoComplete="email" />
            <input
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder={phase === "register" ? "Password (8 or more characters)" : "Password"}
              aria-label="Password"
              required
              minLength={phase === "register" ? 8 : 1}
              autoComplete={phase === "register" ? "new-password" : "current-password"}
            />
            {error && <p className="auth-error" role="alert">{error}</p>}
            <button type="submit" disabled={busy}>{busy ? "Please wait..." : phase === "register" ? "Create account" : "Sign in"}</button>
          </>
        )}
      </form>
    </main>
  );
}
