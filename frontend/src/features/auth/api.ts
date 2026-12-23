import { apiClient } from "@/lib/api-client";
import type { AuthResponse, AuthTokens, User } from "@/types/auth";

export interface LoginInput {
  email: string;
  password: string;
}

export interface RegisterInput {
  email: string;
  password: string;
  first_name?: string;
  last_name?: string;
  phone?: string;
}

export const authApi = {
  // TokenObtainPairView solo devuelve los tokens; el perfil se obtiene aparte con /me/.
  login: (input: LoginInput) => apiClient.post<AuthTokens>("/auth/login/", input).then((r) => r.data),
  register: (input: RegisterInput) => apiClient.post<AuthResponse>("/auth/register/", input).then((r) => r.data),
  logout: (refresh: string) => apiClient.post("/auth/logout/", { refresh }),
  me: () => apiClient.get<User>("/me/").then((r) => r.data),
};
