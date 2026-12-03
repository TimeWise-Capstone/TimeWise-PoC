import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../services/AuthContext.jsx";

export default function RequireAuth({ children }) {
  const { authed } = useAuth();
  const location = useLocation();

  if (!authed) {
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
