import { apiClient } from "@/lib/api-client";
import type { SupplierStore } from "@/types/supplier";

export const supplierAuthApi = {
  /** 200 solo si el usuario autenticado tiene tienda propia (rol proveedor). */
  me: () => apiClient.get<SupplierStore>("/supplier/me/").then((r) => r.data),
};
