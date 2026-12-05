import { useState } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../services/AuthContext.jsx";

export default function Login() {
  const { authed, login, error } = useAuth();
  const location = useLocation();
  const [pending, setPending] = useState(null); // "login" | "signup" | null

  const returnTo = typeof location.state?.from === "string" ? location.state.from : "/";

  if (authed) {
    return <Navigate to={returnTo} replace />;
  }

  async function start(signup) {
    setPending(signup ? "signup" : "login");
    await login({ signup, returnTo });
    // login() only returns when the redirect could not start.
    setPending(null);
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="clock" aria-hidden="true" />
          <span>TimeWise</span>
        </div>
        <h1>Plan your semester, one study block at a time.</h1>
        <p className="auth-lede">
          Sign in to see your courses, priorities and study plan.
        </p>

        {error ? (
          <p className="auth-error" role="alert">{error}</p>
        ) : null}

        <div className="auth-actions">
          <button
            type="button"
            className="btn primary"
            onClick={() => start(false)}
            disabled={pending !== null}
          >
            {pending === "login" ? "Redirecting…" : "Log in"}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => start(true)}
            disabled={pending !== null}
          >
            {pending === "signup" ? "Redirecting…" : "Create account"}
          </button>
        </div>

        <p className="auth-note">
          Sign-in is handled securely by Auth0. TimeWise never sees your password.
        </p>
      </div>
    </main>
  );
}
