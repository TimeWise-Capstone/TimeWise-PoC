import { useEffect, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";

import { useAuth } from "../services/AuthContext.jsx";

export default function AuthCallback() {
  const [params] = useSearchParams();
  const { finishLogin } = useAuth();
  const [status, setStatus] = useState("working");
  const [message, setMessage] = useState("");

  useEffect(() => {
    let cancelled = false;
    finishLogin(params)
      .then(() => {
        if (!cancelled) {
          setStatus("done");
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setStatus("failed");
          setMessage(err.message || "Login failed.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [finishLogin, params]);

  if (status === "done") {
    return <Navigate to="/" replace />;
  }

  return (
    <main className="auth-page">
      <h1>{status === "failed" ? "Login failed" : "Completing sign-in"}</h1>
      {message ? <p className="auth-error">{message}</p> : null}
    </main>
  );
}
