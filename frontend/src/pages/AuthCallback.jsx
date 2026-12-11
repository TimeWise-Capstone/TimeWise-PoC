import { useEffect, useState } from "react";
import { Navigate, useSearchParams } from "react-router-dom";

import { createAccount, getAccountStatus } from "../services/accountApi.js";
import { useAuth } from "../services/AuthContext.jsx";

// Steps: "working" -> "done"
//                  -> "unregistered" (signed in, no TimeWise account yet)
//                  -> "failed"
export default function AuthCallback() {
  const [params] = useSearchParams();
  const { finishLogin, logout } = useAuth();
  const [step, setStep] = useState("working");
  const [message, setMessage] = useState("");
  const [returnTo, setReturnTo] = useState("/");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      const result = await finishLogin(params);
      if (cancelled) return;
      setReturnTo(result?.returnTo || "/");

      if (result?.intent === "signup") {
        await createAccount();
        if (!cancelled) setStep("done");
        return;
      }

      const status = await getAccountStatus();
      if (cancelled) return;
      setStep(status === "registered" ? "done" : "unregistered");
    }

    run().catch((err) => {
      if (cancelled) return;
      setStep("failed");
      setMessage(err.message || "Sign-in failed.");
    });

    return () => {
      cancelled = true;
    };
  }, [finishLogin, params]);

  async function handleCreate() {
    setCreating(true);
    setMessage("");
    try {
      await createAccount();
      setStep("done");
    } catch (err) {
      setMessage(err.message || "Could not create your account.");
    } finally {
      setCreating(false);
    }
  }

  if (step === "done") {
    return <Navigate to={returnTo} replace />;
  }

  if (step === "unregistered") {
    return (
      <main className="auth-page">
        <div className="auth-card">
          <h1>Create your TimeWise account</h1>
          <p className="auth-lede">
            You signed in, but this login is not linked to a TimeWise account yet.
          </p>
          {message ? <p className="auth-error" role="alert">{message}</p> : null}
          <div className="auth-actions">
            <button
              type="button"
              className="btn primary"
              onClick={handleCreate}
              disabled={creating}
            >
              {creating ? "Creating account…" : "Create my account"}
            </button>
            <button type="button" className="btn" onClick={logout} disabled={creating}>
              Use a different login
            </button>
          </div>
        </div>
      </main>
    );
  }

  if (step === "failed") {
    return (
      <main className="auth-page">
        <div className="auth-card">
          <h1>Sign-in failed</h1>
          <p className="auth-error" role="alert">{message}</p>
          <div className="auth-actions">
            <button type="button" className="btn primary" onClick={logout}>
              Sign out and try again
            </button>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className="auth-page">
      <div className="auth-card" role="status" aria-live="polite">
        <h1>Completing sign-in…</h1>
        <p className="auth-lede">Setting up your TimeWise session.</p>
      </div>
    </main>
  );
}
