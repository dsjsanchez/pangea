import { apiClient } from "@/lib/api-client";

export interface PaymentAttempt {
  id: string;
  provider: string;
  reference: string;
  amount: string;
  currency: string;
  status: string;
  checkout_url: string;
  instructions: string;
  receipt: string | null;
  expires_at: string | null;
  created_at: string;
  updated_at: string;
}

export const paymentsApi = {
  list: (orderId: string) => apiClient.get<PaymentAttempt[]>(`/orders/${orderId}/payments/`).then((r) => r.data),
  create: (orderId: string, provider = "transfer") =>
    apiClient.post<PaymentAttempt>(`/orders/${orderId}/payments/`, { provider }).then((r) => r.data),
  uploadReceipt: (orderId: string, paymentId: string, file: File) => {
    const form = new FormData();
    form.append("receipt", file);
    return apiClient
      .post<PaymentAttempt>(`/orders/${orderId}/payments/${paymentId}/receipt/`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },
};
