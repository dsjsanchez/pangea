import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ordersApi } from "./api";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";

export function useDeliverySettings() {
  return useQuery({ queryKey: ["delivery-settings"], queryFn: ordersApi.deliverySettings });
}

export function useQuote() {
  return useMutation({
    mutationFn: (addressId: number) => ordersApi.quote(addressId),
    onError: (error) => toast({ title: "No se pudo cotizar", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useCreateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ quoteId, idempotencyKey }: { quoteId: string; idempotencyKey: string }) =>
      ordersApi.create(quoteId, idempotencyKey),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["orders"] }),
    onError: (error) => toast({ title: "No se pudo crear el pedido", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useOrders() {
  return useQuery({ queryKey: ["orders"], queryFn: ordersApi.list });
}

export function useOrder(id: string | undefined) {
  return useQuery({
    queryKey: ["orders", id],
    queryFn: () => ordersApi.detail(id as string),
    enabled: !!id,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "PENDING_PAYMENT" || status === "PAYMENT_REVIEW" ? 5000 : false;
    },
  });
}

export function useCancelOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason?: string }) => ordersApi.cancel(id, reason),
    onSuccess: (order) => {
      queryClient.setQueryData(["orders", order.id], order);
      toast({ title: "Pedido cancelado" });
    },
    onError: (error) => toast({ title: "No se pudo cancelar", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}
