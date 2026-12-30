import { apiClient } from "@/lib/api-client";
import type { Order, OrderStatus, Quote } from "@/types/orders";

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const ordersApi = {
  deliverySettings: () => apiClient.get<{ requires_location: boolean }>("/delivery/settings/").then((r) => r.data),
  quote: (addressId: number) => apiClient.post<Quote>("/checkout/quote/", { address_id: addressId }).then((r) => r.data),
  create: (quoteId: string, idempotencyKey: string) =>
    apiClient
      .post<Order>("/orders/", { quote_id: quoteId }, { headers: { "Idempotency-Key": idempotencyKey } })
      .then((r) => r.data),
  list: () => apiClient.get<Paginated<Order>>("/orders/").then((r) => r.data),
  detail: (id: string) => apiClient.get<Order>(`/orders/${id}/`).then((r) => r.data),
  cancel: (id: string, reason?: string) => apiClient.post<Order>(`/orders/${id}/cancel/`, { reason }).then((r) => r.data),
};

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  PENDING_PAYMENT: "Pendiente de pago",
  PAID: "Pagado",
  PREPARING: "En preparación",
  OUT_FOR_DELIVERY: "En camino",
  DELIVERED: "Entregado",
  CANCELLED: "Cancelado",
  PAYMENT_REVIEW: "En revisión de pago",
};
