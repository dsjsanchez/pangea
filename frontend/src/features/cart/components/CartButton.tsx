import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShoppingCart, Trash2 } from "lucide-react";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { QuantityStepper } from "@/features/catalog/components/QuantityStepper";
import { useListsStore } from "@/stores/lists-store";
import { formatMoney } from "@/lib/utils";
import { useSyncActiveListToCart } from "../sync";
import { EmptyState } from "@/components/feedback/states";

export function CartButton() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const lists = useListsStore((s) => s.lists);
  const activeListId = useListsStore((s) => s.activeListId);
  const setQuantity = useListsStore((s) => s.setQuantity);
  const activeList = lists.find((l) => l.id === activeListId);
  const items = activeList?.items ?? [];
  const totalQuantity = items.reduce((sum, i) => sum + i.quantity, 0);
  const subtotal = items.reduce((sum, i) => sum + Number(i.price) * i.quantity, 0);
  const sync = useSyncActiveListToCart();

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="default" className="relative gap-2">
          <ShoppingCart className="h-4 w-4" /> Ver carrito
          {totalQuantity > 0 && (
            <span className="absolute -right-2 -top-2 flex h-5 min-w-5 items-center justify-center rounded-full bg-pangea-lavender px-1 text-xs font-bold text-pangea-green-dark">
              {totalQuantity}
            </span>
          )}
        </Button>
      </SheetTrigger>
      <SheetContent side="right">
        <SheetTitle className="font-serif text-xl">{activeList?.name ?? "Tu carrito"}</SheetTitle>
        <div className="flex-1 overflow-y-auto">
          {items.length === 0 ? (
            <EmptyState title="Tu lista está vacía" description="Agrega productos desde el catálogo." />
          ) : (
            <ul className="flex flex-col gap-3">
              {items.map((item) => (
                <li key={`${item.offerId}:${item.productUnitId}`} className="flex items-center gap-3 border-b border-border pb-3">
                  <div className="flex-1">
                    <p className="text-sm font-medium">{item.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {item.unitName || "Unidad"} · {formatMoney(item.price)}
                    </p>
                  </div>
                  <QuantityStepper
                    quantity={item.quantity}
                    onChange={(q) => setQuantity(activeListId, item.offerId, item.productUnitId, q)}
                  />
                  <button
                    aria-label="Quitar producto"
                    onClick={() => setQuantity(activeListId, item.offerId, item.productUnitId, 0)}
                    className="text-muted-foreground hover:text-destructive"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {items.length > 0 && (
          <div className="flex flex-col gap-3 border-t border-border pt-4">
            <div className="flex items-center justify-between font-medium">
              <span>Subtotal estimado</span>
              <span>{formatMoney(subtotal)}</span>
            </div>
            <p className="text-xs text-muted-foreground">
              Los precios se actualizan al continuar al checkout.
            </p>
            <Button
              size="lg"
              disabled={sync.isPending}
              onClick={async () => {
                await sync.mutateAsync();
                setOpen(false);
                navigate("/checkout");
              }}
            >
              {sync.isPending ? "Preparando checkout…" : "Continuar al checkout"}
            </Button>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
