import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { supplierApi } from "./api";
import type { SupplierOfferCreateInput, SupplierOfferUpdateInput } from "@/types/supplier";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";

export function useSupplierStore() {
  return useQuery({ queryKey: ["supplier-store"], queryFn: supplierApi.me, retry: false });
}

export function useSupplierOffers() {
  return useQuery({ queryKey: ["supplier-offers"], queryFn: supplierApi.offers });
}

export function useCreateSupplierOffer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: SupplierOfferCreateInput) => supplierApi.create(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["supplier-offers"] });
      toast({ title: "Producto publicado", variant: "success" });
    },
    onError: (error) => toast({ title: "No se pudo publicar", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useUpdateSupplierOffer() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: SupplierOfferUpdateInput }) => supplierApi.update(id, input),
    onSuccess: (offer) => {
      queryClient.setQueryData<{ count: number; results: typeof offer[] } | undefined>(["supplier-offers"], (prev) => {
        if (!prev) return prev;
        return { ...prev, results: prev.results.map((o) => (o.id === offer.id ? offer : o)) } as typeof prev;
      });
    },
    onError: (error) => toast({ title: "No se pudo guardar", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useImportSupplierCsv() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => supplierApi.importCsv(file),
    onSuccess: (report) => {
      queryClient.invalidateQueries({ queryKey: ["supplier-offers"] });
      toast({ title: `Importación completa`, description: `${report.created} creados, ${report.updated} actualizados.`, variant: "success" });
    },
    onError: (error) => toast({ title: "No se pudo importar el CSV", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}
