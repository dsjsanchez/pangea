import { useMemo, useState } from "react";
import type { Product, ProductUnitPrice } from "@/types/catalog";
import { QuantityStepper } from "./QuantityStepper";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { formatMoney } from "@/lib/utils";
import { useListsStore } from "@/stores/lists-store";

function useSelectedUnit(units: ProductUnitPrice[]) {
  const [productUnitId, setProductUnitId] = useState(units[0]?.product_unit_id);
  const selected = units.find((u) => u.product_unit_id === productUnitId) ?? units[0];
  return { selected, productUnitId: selected?.product_unit_id, setProductUnitId };
}

function UnitSelect({
  units,
  value,
  onChange,
}: {
  units: ProductUnitPrice[];
  value: number | undefined;
  onChange: (productUnitId: number) => void;
}) {
  if (units.length <= 1) {
    return (
      <span className="inline-flex items-center rounded-lg border border-input bg-white px-2.5 py-1 text-xs">
        {units[0]?.name ?? "Sin definir"}
      </span>
    );
  }
  return (
    <Select value={String(value)} onValueChange={(v) => onChange(Number(v))}>
      <SelectTrigger className="h-8 w-auto min-w-28 text-xs">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {units.map((u) => (
          <SelectItem key={u.product_unit_id} value={String(u.product_unit_id)}>
            {u.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function useCartQuantity(offerId: number | null, productUnitId: number | undefined) {
  const activeListId = useListsStore((s) => s.activeListId);
  const lists = useListsStore((s) => s.lists);
  const setQuantity = useListsStore((s) => s.setQuantity);
  const upsertItem = useListsStore((s) => s.upsertItem);

  const quantity = useMemo(() => {
    if (!offerId || !productUnitId) return 0;
    const active = lists.find((l) => l.id === activeListId);
    return active?.items.find((i) => i.offerId === offerId && i.productUnitId === productUnitId)?.quantity ?? 0;
  }, [lists, activeListId, offerId, productUnitId]);

  const handleQuantity = (product: Product, unit: ProductUnitPrice, newQuantity: number) => {
    if (!product.offer_id) return;
    if (newQuantity > 0) {
      upsertItem(activeListId, {
        offerId: product.offer_id,
        productUnitId: unit.product_unit_id,
        productId: product.id,
        name: product.name,
        unitName: unit.name,
        price: unit.price,
        quantity: newQuantity,
      });
    } else {
      setQuantity(activeListId, product.offer_id, unit.product_unit_id, 0);
    }
  };

  return { quantity, handleQuantity };
}

function ProductTableRow({ product, categoryName }: { product: Product; categoryName: string }) {
  const { selected, productUnitId, setProductUnitId } = useSelectedUnit(product.units);
  const { quantity, handleQuantity } = useCartQuantity(product.offer_id, productUnitId);
  const subtotal = selected ? (Number(selected.price) * quantity).toFixed(2) : "0.00";

  return (
    <tr className="border-b border-border last:border-0 hover:bg-muted/40">
      <td className="px-4 py-3 text-muted-foreground">{categoryName}</td>
      <td className="px-4 py-3 font-medium">
        {product.name}
        {product.brand && <span className="ml-1 text-xs text-muted-foreground">({product.brand})</span>}
        {!product.available && (
          <Badge variant="warning" className="ml-2">
            Sin stock
          </Badge>
        )}
      </td>
      <td className="px-4 py-3">
        <UnitSelect units={product.units} value={productUnitId} onChange={setProductUnitId} />
      </td>
      <td className="px-4 py-3 tabular-nums">{selected ? formatMoney(selected.price) : "—"}</td>
      <td className="px-4 py-3">
        <QuantityStepper
          quantity={quantity}
          max={selected?.available === false ? 0 : undefined}
          onChange={(q) => selected && handleQuantity(product, selected, q)}
        />
      </td>
      <td className="px-4 py-3 text-right tabular-nums font-medium">{quantity > 0 ? formatMoney(subtotal) : "—"}</td>
    </tr>
  );
}

function ProductMobileCard({ product }: { product: Product }) {
  const { selected, productUnitId, setProductUnitId } = useSelectedUnit(product.units);
  const { quantity, handleQuantity } = useCartQuantity(product.offer_id, productUnitId);
  const subtotal = selected ? (Number(selected.price) * quantity).toFixed(2) : "0.00";

  return (
    <div className="rounded-xl border border-border bg-card p-3 shadow-subtle">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-medium">{product.name}</p>
          <UnitSelect units={product.units} value={productUnitId} onChange={setProductUnitId} />
        </div>
        <p className="shrink-0 font-medium tabular-nums">{selected ? formatMoney(selected.price) : "—"}</p>
      </div>
      {!product.available && (
        <Badge variant="warning" className="mt-2">
          Sin stock
        </Badge>
      )}
      <div className="mt-3 flex items-center justify-between">
        <QuantityStepper
          quantity={quantity}
          max={selected?.available === false ? 0 : undefined}
          onChange={(q) => selected && handleQuantity(product, selected, q)}
        />
        <span className="text-sm font-semibold tabular-nums">{quantity > 0 ? formatMoney(subtotal) : "—"}</span>
      </div>
    </div>
  );
}

export function CategoryTable({
  categoryName,
  categorySlug,
  products,
  totalCount,
}: {
  categoryName: string;
  categorySlug: string;
  products: Product[];
  totalCount: number;
}) {
  return (
    <section id={`category-${categorySlug}`} className="scroll-mt-32">
      <div className="mb-2 flex items-center justify-between rounded-t-xl bg-pangea-green px-4 py-3 text-white">
        <h2 className="font-serif text-lg font-semibold">{categoryName}</h2>
        <span className="text-sm text-white/80">{totalCount} productos</span>
      </div>

      {/* Tabla: escritorio/tablet */}
      <div className="hidden overflow-x-auto rounded-b-xl border border-t-0 border-border bg-card sm:block">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border bg-muted/60 text-xs uppercase tracking-wide text-muted-foreground">
            <tr>
              <th className="px-4 py-2 font-medium">Subcategoría</th>
              <th className="px-4 py-2 font-medium">Producto</th>
              <th className="px-4 py-2 font-medium">Unidad de venta</th>
              <th className="px-4 py-2 font-medium">Precio</th>
              <th className="px-4 py-2 font-medium">Cantidad</th>
              <th className="px-4 py-2 text-right font-medium">Subtotal</th>
            </tr>
          </thead>
          <tbody>
            {products.map((p) => (
              <ProductTableRow key={p.id} product={p} categoryName={categoryName} />
            ))}
          </tbody>
        </table>
      </div>

      {/* Tarjetas: móvil */}
      <div className="flex flex-col gap-2 sm:hidden">
        {products.map((p) => (
          <ProductMobileCard key={p.id} product={p} />
        ))}
      </div>
    </section>
  );
}
