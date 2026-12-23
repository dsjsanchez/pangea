import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AuthTokens, User } from "@/types/auth";

interface AuthState {
  user: User | null;
  tokens: AuthTokens | null;
  /** true si el usuario autenticado tiene tienda propia (rol proveedor). */
  isSupplier: boolean;
  setSession: (user: User, tokens: AuthTokens, isSupplier?: boolean) => void;
  setTokens: (tokens: AuthTokens) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      tokens: null,
      isSupplier: false,
      setSession: (user, tokens, isSupplier = false) => set({ user, tokens, isSupplier }),
      setTokens: (tokens) => set({ tokens }),
      clear: () => set({ user: null, tokens: null, isSupplier: false }),
    }),
    { name: "pangea-auth" },
  ),
);
