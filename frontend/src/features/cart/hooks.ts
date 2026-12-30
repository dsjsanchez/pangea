import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { cartApi } from "./api";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";
import { useAuthStore } from "@/stores/auth-store";

export function useCart() {
  const tokens = useAuthStore((s) => s.tokens);
  return useQuery({
    queryKey: ["cart"],
    queryFn: cartApi.get,
    enabled: !!tokens,
  });
}

export function useAddCartItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      marketId,
      offerId,
      productUnitId,
      quantity,
    }: {
      marketId: number;
      offerId: number;
      productUnitId: number;
      quantity: number;
    }) => cartApi.addItem(marketId, offerId, productUnitId, quantity),
    onSuccess: (cart) => {
      queryClient.setQueryData(["cart"], cart);
      toast({ title: "Agregado al carrito", variant: "success" });
    },
    onError: (error) => toast({ title: "No se pudo agregar", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useUpdateCartItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, quantity }: { itemId: number; quantity: number }) => cartApi.updateItem(itemId, quantity),
    onSuccess: (cart) => queryClient.setQueryData(["cart"], cart),
    onError: (error) => toast({ title: "No se pudo actualizar", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}

export function useRemoveCartItem() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (itemId: number) => cartApi.removeItem(itemId),
    onSuccess: (cart) => queryClient.setQueryData(["cart"], cart),
    onError: (error) => toast({ title: "No se pudo quitar el producto", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}
