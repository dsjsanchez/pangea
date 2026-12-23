import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useAuthStore } from "@/stores/auth-store";

export function RequireAuth({ children }: { children: ReactNode }) {
  const tokens = useAuthStore((s) => s.tokens);
  if (!tokens) return <Navigate to="/iniciar-sesion" replace />;
  return <>{children}</>;
}

export function RequireSupplier({ children }: { children: ReactNode }) {
  const tokens = useAuthStore((s) => s.tokens);
  const isSupplier = useAuthStore((s) => s.isSupplier);
  if (!tokens) return <Navigate to="/iniciar-sesion" replace />;
  if (!isSupplier) return <Navigate to="/" replace />;
  return <>{children}</>;
}
