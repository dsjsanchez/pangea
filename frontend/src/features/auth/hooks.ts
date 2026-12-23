import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { authApi, type LoginInput, type RegisterInput } from "./api";
import { supplierAuthApi } from "@/features/supplier/supplier-auth-api";
import { useAuthStore } from "@/stores/auth-store";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";

async function detectIsSupplier() {
  try {
    await supplierAuthApi.me();
    return true;
  } catch {
    return false;
  }
}

export function useCurrentUser() {
  const tokens = useAuthStore((s) => s.tokens);
  return useQuery({
    queryKey: ["me"],
    queryFn: authApi.me,
    enabled: !!tokens,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const setSession = useAuthStore((s) => s.setSession);
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (input: LoginInput) => authApi.login(input),
    onSuccess: async (tokens) => {
      useAuthStore.getState().setTokens(tokens);
      const user = await authApi.me();
      const isSupplier = await detectIsSupplier();
      setSession(user, tokens, isSupplier);
      toast({ title: `Hola, ${user.first_name || user.email}`, variant: "success" });
      navigate(isSupplier ? "/proveedor/precios" : "/");
    },
    onError: (error) => toast({ title: "No pudimos iniciar sesión", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useRegister() {
  const setSession = useAuthStore((s) => s.setSession);
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (input: RegisterInput) => authApi.register(input),
    onSuccess: (data) => {
      setSession(data.user, { access: data.access, refresh: data.refresh }, false);
      toast({ title: `Bienvenido a Pangea, ${data.user.first_name || data.user.email}`, variant: "success" });
      navigate("/");
    },
    onError: (error) => toast({ title: "No pudimos crear tu cuenta", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useLogout() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const clear = useAuthStore((s) => s.clear);
  return useMutation({
    mutationFn: async () => {
      const refresh = useAuthStore.getState().tokens?.refresh;
      if (refresh) await authApi.logout(refresh).catch(() => undefined);
    },
    onSettled: () => {
      clear();
      queryClient.clear();
      navigate("/iniciar-sesion");
    },
  });
}
