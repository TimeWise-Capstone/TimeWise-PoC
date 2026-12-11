import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../services/AuthContext.jsx";

// In local-demo mode (see vite.config.js) the Vite proxy attaches the
// development token, so Auth0 login is skipped. Always false in real builds.
const LOCAL_DEMO =
  typeof __TIMEWISE_LOCAL_DEMO__ !== "undefined" && __TIMEWISE_LOCAL_DEMO__;

export default function RequireAuth({ children }) {
  const { authed } = useAuth();
  const location = useLocation();

  if (!authed && !LOCAL_DEMO) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }

  return children;
}
