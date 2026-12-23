import { apiClient } from "@/lib/api-client";
import type { SupplierOffer, SupplierOfferCreateInput, SupplierOfferUpdateInput, SupplierStore } from "@/types/supplier";

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const supplierApi = {
  me: () => apiClient.get<SupplierStore>("/supplier/me/").then((r) => r.data),
  offers: () => apiClient.get<Paginated<SupplierOffer>>("/supplier/products/", { params: { page_size: 100 } }).then((r) => r.data),
  create: (input: SupplierOfferCreateInput) => apiClient.post<SupplierOffer>("/supplier/products/", input).then((r) => r.data),
  update: (id: number, input: SupplierOfferUpdateInput) =>
    apiClient.patch<SupplierOffer>(`/supplier/products/${id}/`, input).then((r) => r.data),
  importCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiClient
      .post<{ rows: number; created: number; updated: number; errors: unknown[] }>("/supplier/products/import-csv/", form, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },
};
