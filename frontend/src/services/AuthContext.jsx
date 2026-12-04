import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  beginLogin,
  completeLogin,
  getAccessToken,
  isAuthenticated,
  logout as clearSession,
} from "./authClient.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [authed, setAuthed] = useState(() => isAuthenticated());
  const [error, setError] = useState(null);

  // Re-check session when another tab logs in/out.
  useEffect(() => {
    function onStorage() {
      setAuthed(isAuthenticated());
    }
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // options: { signup?: boolean, returnTo?: string }
  const login = useCallback(async (options) => {
    setError(null);
    try {
      await beginLogin(options);
    } catch (err) {
      setError(err.message || "Could not start Auth0 login.");
    }
  }, []);

  const finishLogin = useCallback(async (searchParams) => {
    setError(null);
    try {
      const result = await completeLogin(searchParams);
      setAuthed(true);
      return result;
    } catch (err) {
      setError(err.message || "Auth0 login did not complete.");
      setAuthed(false);
      throw err;
    }
  }, []);

  const logout = useCallback(() => {
    clearSession();
    setAuthed(false);
  }, []);

  const value = useMemo(
    () => ({
      authed,
      error,
      login,
      finishLogin,
      logout,
      getAccessToken,
    }),
    [authed, error, login, finishLogin, logout],
  );

  return (
    <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
  );
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (value === null) {
    throw new Error("useAuth must be used inside <AuthProvider>.");
  }
  return value;
}
