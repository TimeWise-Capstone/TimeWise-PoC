import React from "react";
import ReactDOM from "react-dom/client";
import { HashRouter } from "react-router-dom";
import App from "./App.jsx";
import { AuthProvider } from "./services/AuthContext.jsx";
import "./styles/tokens.css";
import "./styles.css";
import "./styles/layout.css";

// Auth0 redirects to the plain path /auth/callback?code=...&state=...
// (callback URLs cannot contain a fragment), but the app uses HashRouter.
// Move the query into the hash route before the router reads it.
if (window.location.pathname === "/auth/callback") {
  window.history.replaceState(
    null,
    "",
    `/#/auth/callback${window.location.search}`,
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <HashRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </HashRouter>
  </React.StrictMode>,
);
