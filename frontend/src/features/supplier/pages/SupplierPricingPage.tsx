import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Button } from "@/components/ui/button";
import { LoadingState, ErrorState, EmptyState } from "@/components/feedback/states";
import { useSupplierOffers, useUpdateSupplierOffer } from "../hooks";
import { ProductPriceCard } from "../components/ProductPriceCard";
import { AddProductDialog } from "../components/AddProductDialog";
import { useAuthStore } from "@/stores/auth-store";
import { useLogout } from "@/features/auth/hooks";

function isUpdatedToday(iso: string) {
  const d = new Date(iso);
  const now = new Date();
  return d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
}

export default function SupplierPricingPage() {
  const user = useAuthStore((s) => s.user);
  const logout = useLogout();
  const navigate = useNavigate();
  const offersQuery = useSupplierOffers();
  const updateOffer = useUpdateSupplierOffer();
  const [search, setSearch] = useState("");
  const [dirty, setDirty] = useState<Record<string, { offerId: number; productUnitId: number; price: string }>>({});
  const [saving, setSaving] = useState(false);

  const offers = useMemo(() => offersQuery.data?.results ?? [], [offersQuery.data]);
  const filtered = useMemo(
    () => offers.filter((o) => o.name.toLowerCase().includes(search.toLowerCase())),
    [offers, search],
  );
  const updatedToday = offers.filter((o) => isUpdatedToday(o.updated_at)).length;
  const progress = offers.length ? Math.round((updatedToday / offers.length) * 100) : 0;

  const grouped = useMemo(() => {
    const map = new Map<string, typeof filtered>();
    for (const o of filtered) {
      const key = o.category ?? "Sin categoría";
      map.set(key, [...(map.get(key) ?? []), o]);
    }
    return Array.from(map.entries());
  }, [filtered]);

  const handleSave = async () => {
    const entries = Object.values(dirty);
    if (!entries.length) return;
    setSaving(true);
    try {
      const byOffer = new Map<number, { product_unit: number; price: string }[]>();
      for (const { offerId, productUnitId, price } of entries) {
        byOffer.set(offerId, [...(byOffer.get(offerId) ?? []), { product_unit: productUnitId, price }]);
      }
      await Promise.all(
        Array.from(byOffer.entries()).map(([id, unit_prices]) => updateOffer.mutateAsync({ id, input: { unit_prices } })),
      );
      setDirty({});
    } finally {
      setSaving(false);
    }
  };

  if (offersQuery.isLoading) return <LoadingState label="Cargando tus productos…" />;
  if (offersQuery.isError) return <ErrorState onRetry={() => offersQuery.refetch()} />;

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col bg-background">
      <header className="bg-pangea-green px-4 pb-5 pt-6 text-white">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="font-serif text-xl font-semibold">Hola, {user?.first_name || user?.email}</h1>
            <p className="text-xs text-white/70">
              {new Intl.DateTimeFormat("es-EC", { weekday: "long", day: "2-digit", month: "long" }).format(new Date())}
            </p>
          </div>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              logout.mutate();
              navigate("/iniciar-sesion");
            }}
          >
            Salir
          </Button>
        </div>
        <div className="mt-4 flex flex-col gap-1.5">
          <Progress value={progress} />
          <p className="text-xs text-white/80">
            {updatedToday} de {offers.length} productos actualizados hoy
          </p>
        </div>
      </header>

      <div className="flex-1 px-4 pb-28 pt-4">
        <div className="mb-4 flex items-center gap-2">
          <Input placeholder="Buscar producto" value={search} onChange={(e) => setSearch(e.target.value)} className="h-11" />
          <AddProductDialog />
        </div>

        {grouped.length === 0 ? (
          <EmptyState title="No tienes productos" description="Publica tu primer producto para empezar a vender." />
        ) : (
          grouped.map(([category, items]) => (
            <section key={category} className="mb-5">
              <h2 className="mb-2 font-serif text-base font-semibold">{category}</h2>
              <div className="flex flex-col gap-3">
                {items.map((offer) => (
                  <ProductPriceCard
                    key={offer.id}
                    offer={offer}
                    onDirtyChange={(offerId, productUnitId, price) =>
                      setDirty((d) => {
                        const key = `${offerId}:${productUnitId}`;
                        const next = { ...d };
                        if (price === null) delete next[key];
                        else next[key] = { offerId, productUnitId, price };
                        return next;
                      })
                    }
                  />
                ))}
              </div>
            </section>
          ))
        )}
      </div>

      <div className="fixed inset-x-0 bottom-0 mx-auto max-w-md border-t border-border bg-white p-4">
        <Button size="lg" className="w-full" disabled={!Object.keys(dirty).length || saving} onClick={handleSave}>
          {saving ? "Guardando…" : `Guardar precios${Object.keys(dirty).length ? ` (${Object.keys(dirty).length})` : ""}`}
        </Button>
      </div>
    </div>
  );
}
