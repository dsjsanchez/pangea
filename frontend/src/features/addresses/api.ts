import { apiClient } from "@/lib/api-client";

export interface Address {
  id: number;
  address_line: string;
  city: string;
  reference: string;
  latitude: string | null;
  longitude: string | null;
  created_at: string;
  updated_at: string;
}

export type AddressInput = Omit<Address, "id" | "created_at" | "updated_at">;

export const addressesApi = {
  list: () => apiClient.get<Address[] | { results: Address[] }>("/addresses/").then((r) => r.data),
  create: (input: Partial<AddressInput>) => apiClient.post<Address>("/addresses/", input).then((r) => r.data),
  update: (id: number, input: Partial<AddressInput>) =>
    apiClient.patch<Address>(`/addresses/${id}/`, input).then((r) => r.data),
};
