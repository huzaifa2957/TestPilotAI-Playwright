import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { tokenStore } from "../api/client";
import { login as apiLogin, me } from "../api/endpoints";
import type { UserOut } from "../api/types";

interface AuthState {
  token: string | null;
  user: UserOut | null;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

/** Holds the session token (FR1.2) and the signed-in user shown in the top bar. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(tokenStore.get());
  const [user, setUser] = useState<UserOut | null>(null);

  useEffect(() => {
    if (!token) {
      setUser(null);
      return;
    }
    let cancelled = false;
    me()
      .then((u) => !cancelled && setUser(u))
      .catch(() => undefined); // a 401 is handled by the client (redirect to sign-in)
    return () => {
      cancelled = true;
    };
  }, [token]);

  const signIn = useCallback(async (email: string, password: string) => {
    const result = await apiLogin(email, password);
    tokenStore.set(result.access_token);
    setToken(result.access_token);
  }, []);

  const signOut = useCallback(() => {
    tokenStore.clear();
    setToken(null);
  }, []);

  const value = useMemo(() => ({ token, user, signIn, signOut }), [token, user, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** Access the auth state. */
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
