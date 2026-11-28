"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { apiSend, toLogin } from "@/lib/api";

export type User = {
  user_id: number; email: string; full_name: string; role: "admin" | "manager" | "analyst";
  role_label: string; permissions: string[];
};
type Ctx = { user: User | null; loading: boolean; can: (p: string) => boolean; logout: () => Promise<void>; refresh: () => void };

const AuthContext = createContext<Ctx>({ user: null, loading: true, can: () => false, logout: async () => {}, refresh: () => {} });

/** Loads the logged-in user once (GET /api/auth/me) and shares it with every page. */
export function AuthProvider({ children, enabled }: { children: ReactNode; enabled: boolean }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(enabled);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    setLoading(true);
    fetch("/api/auth/me")
      .then((r) => (r.status === 401 ? (toLogin(), null) : r.json()))
      .then((u) => setUser(u))
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, [enabled, tick]);

  const logout = async () => {
    await apiSend("POST", "/auth/logout").catch(() => null);
    window.location.href = "/login";
  };
  const can = (p: string) => !!user?.permissions.includes(p);
  return <AuthContext.Provider value={{ user, loading, can, logout, refresh: () => setTick((t) => t + 1) }}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
