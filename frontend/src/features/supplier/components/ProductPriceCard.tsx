import { useEffect, useState } from "react";
import type { SupplierOffer, SupplierUnitPrice } from "@/types/supplier";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { relativeDays, formatMoney } from "@/lib/utils";

function UnitPriceRow({
  offerId,
  unit,
  onDirtyChange,
}: {
  offerId: number;
  unit: SupplierUnitPrice;
  onDirtyChange: (offerId: number, productUnitId: number, price: string | null) => void;
}) {
  const [price, setPrice] = useState(unit.price ?? "");

  useEffect(() => setPrice(unit.price ?? ""), [unit.price]);

  return (
    <div className="flex items-center gap-3 border-t border-border py-2 first:border-t-0 first:pt-0">
      <div className="flex-1">
        <p className="text-sm font-medium">{unit.name}</p>
        <p className="text-xs text-muted-foreground">
          {unit.price ? `Último precio: ${formatMoney(unit.price)}` : "Todavía no has puesto precio"}
        </p>
      </div>
      <Input
        type="number"
        step="0.01"
        min="0"
        inputMode="decimal"
        placeholder="Precio"
        value={price}
        onChange={(e) => {
          setPrice(e.target.value);
          onDirtyChange(offerId, unit.product_unit_id, e.target.value !== (unit.price ?? "") ? e.target.value : null);
        }}
        className="h-10 w-28 text-right font-semibold tabular-nums"
      />
    </div>
  );
}

export function ProductPriceCard({
  offer,
  onDirtyChange,
}: {
  offer: SupplierOffer;
  onDirtyChange: (offerId: number, productUnitId: number, price: string | null) => void;
}) {
  return (
    <div className="rounded-xl border border-border bg-card p-4 shadow-subtle">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-medium">{offer.name}</p>
          <p className="text-xs text-muted-foreground">{offer.unit_prices.length} unidad(es) de venta</p>
        </div>
        {offer.is_selected && <Badge variant="success">Visible al cliente</Badge>}
        {!offer.is_active && <Badge variant="warning">Inactivo</Badge>}
      </div>

      <div className="mt-2">
        {offer.unit_prices.map((unit) => (
          <UnitPriceRow key={unit.product_unit_id} offerId={offer.id} unit={unit} onDirtyChange={onDirtyChange} />
        ))}
      </div>

      <p className="mt-2 text-right text-xs text-muted-foreground">{relativeDays(offer.updated_at)}</p>
    </div>
  );
}

