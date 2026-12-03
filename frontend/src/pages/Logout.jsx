import { useEffect } from "react";

import { useAuth } from "../services/AuthContext.jsx";

export default function Logout() {
  const { logout } = useAuth();

  useEffect(() => {
    logout();
  }, [logout]);

  return (
    <main className="auth-page">
      <h1>Signing you out</h1>
      <p>Returning you to Auth0...</p>
    </main>
  );
}
