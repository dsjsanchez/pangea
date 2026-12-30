import { apiClient } from "@/lib/api-client";
import type { Cart } from "@/types/cart";

export const cartApi = {
  get: () => apiClient.get<Cart>("/cart/").then((r) => r.data),
  setMarket: (market_id: number) => apiClient.put<Cart>("/cart/market/", { market_id }).then((r) => r.data),
  addItem: (market_id: number, offer_id: number, product_unit_id: number, quantity: number) =>
    apiClient.post<Cart>("/cart/items/", { market_id, offer_id, product_unit_id, quantity }).then((r) => r.data),
  updateItem: (itemId: number, quantity: number) =>
    apiClient.patch<Cart>(`/cart/items/${itemId}/`, { quantity }).then((r) => r.data),
  removeItem: (itemId: number) => apiClient.delete<Cart>(`/cart/items/${itemId}/`).then((r) => r.data),
};
