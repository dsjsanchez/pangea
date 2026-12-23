import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { paymentsApi } from "./api";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";

export function usePayments(orderId: string | undefined) {
  return useQuery({
    queryKey: ["payments", orderId],
    queryFn: () => paymentsApi.list(orderId as string),
    enabled: !!orderId,
  });
}

export function useCreatePayment(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => paymentsApi.create(orderId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["payments", orderId] }),
    onError: (error) => toast({ title: "No se pudo generar el pago", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useUploadReceipt(orderId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ paymentId, file }: { paymentId: string; file: File }) => paymentsApi.uploadReceipt(orderId, paymentId, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["payments", orderId] });
      toast({ title: "Comprobante enviado", description: "Un administrador confirmará tu pago en breve.", variant: "success" });
    },
    onError: (error) => toast({ title: "No se pudo subir el comprobante", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}
