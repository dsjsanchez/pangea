import { useMutation, useQueryClient } from "@tanstack/react-query";
import { cartApi } from "./api";
import { useListsStore } from "@/stores/lists-store";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";
import { useMarketStore } from "@/stores/market-store";

/**
 * Hace que el carrito real del backend refleje exactamente la lista de compra activa:
 * agrega/ajusta cantidades de los productos de la lista y quita del carrito lo que ya no está en ella.
 */
export function useSyncActiveListToCart() {
  const queryClient = useQueryClient();
  const lists = useListsStore((s) => s.lists);
  const activeListId = useListsStore((s) => s.activeListId);
  const marketId = useMarketStore((s) => s.selectedMarketId);

  return useMutation({
    mutationFn: async () => {
      if (!marketId) throw new Error("Selecciona un mercado antes de continuar.");
      await cartApi.setMarket(marketId);
      const activeList = lists.find((l) => l.id === activeListId);
      const items = activeList?.items ?? [];
      const cart = await cartApi.get();

      const key = (offerId: number, productUnitId: number) => `${offerId}:${productUnitId}`;
      const byKey = new Map(cart.items.map((i) => [key(i.offer_id, i.product_unit_id), i]));

      for (const draftItem of items) {
        const k = key(draftItem.offerId, draftItem.productUnitId);
        const existing = byKey.get(k);
        if (existing) {
          if (existing.quantity !== draftItem.quantity) {
            await cartApi.updateItem(existing.id, draftItem.quantity);
          }
          byKey.delete(k);
        } else {
          await cartApi.addItem(marketId, draftItem.offerId, draftItem.productUnitId, draftItem.quantity);
        }
      }
      // Lo que queda en byKey estaba en el carrito pero ya no está en la lista activa.
      for (const leftover of byKey.values()) {
        await cartApi.removeItem(leftover.id);
      }
      return cartApi.get();
    },
    onSuccess: (cart) => queryClient.setQueryData(["cart"], cart),
    onError: (error) => toast({ title: "No se pudo sincronizar el carrito", description: getApiErrorMessage(error), variant: "destructive" }),
  });
}
