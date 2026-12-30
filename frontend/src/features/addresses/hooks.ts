import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { addressesApi, type AddressInput } from "./api";
import { useAuthStore } from "@/stores/auth-store";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";

export function useAddresses() {
  const tokens = useAuthStore((s) => s.tokens);
  return useQuery({
    queryKey: ["addresses"],
    queryFn: () => addressesApi.list().then((d) => (Array.isArray(d) ? d : d.results)),
    enabled: !!tokens,
  });
}

export function useCreateAddress() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: Partial<AddressInput>) => addressesApi.create(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["addresses"] });
      toast({ title: "Dirección guardada", variant: "success" });
    },
    onError: (error) => toast({ title: "No se pudo guardar la dirección", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useUpdateAddress() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: Partial<AddressInput> }) => addressesApi.update(id, input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["addresses"] }),
    onError: (error) => toast({ title: "No se pudo guardar la ubicación", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}
