import { useEffect } from "react";
import { Navigate } from "react-router-dom";

import { useAuth } from "../services/AuthContext.jsx";

export default function Login() {
  const { authed, login, error } = useAuth();

  useEffect(() => {
    if (!authed) {
      login();
    }
  }, [authed, login]);

  if (authed) {
    return <Navigate to="/" replace />;
  }

  return (
    <main className="auth-page">
      <h1>Signing you in</h1>
      <p>Redirecting to Auth0...</p>
      {error ? <p className="auth-error">{error}</p> : null}
    </main>
  );
}
