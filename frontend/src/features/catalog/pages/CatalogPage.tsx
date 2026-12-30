import { useMemo, useState } from "react";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { catalogApi } from "../api";
import { useCategories, useMarkets } from "../hooks";
import { SearchBar } from "../components/SearchBar";
import { CategoryNav } from "../components/CategoryNav";
import { CategoryTable } from "../components/CategoryTable";
import { LoadingState, ErrorState, EmptyState } from "@/components/feedback/states";
import { ListPicker } from "@/features/lists/components/ListPicker";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useListsStore } from "@/stores/lists-store";
import { useMarketStore } from "@/stores/market-store";
import { useAuthStore } from "@/stores/auth-store";
import { cartApi } from "@/features/cart/api";
import { toast } from "@/components/ui/use-toast";
import { getApiErrorMessage } from "@/lib/api-client";
import type { Category } from "@/types/catalog";

const PAGE_SIZE = 100;

export default function CatalogPage() {
  const [search, setSearch] = useState("");
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [switchingMarket, setSwitchingMarket] = useState(false);
  const queryClient = useQueryClient();
  const selectedMarketId = useMarketStore((s) => s.selectedMarketId);
  const setSelectedMarketId = useMarketStore((s) => s.selectMarket);
  const lists = useListsStore((s) => s.lists);
  const tokens = useAuthStore((s) => s.tokens);
  const marketsQuery = useMarkets();
  const categoriesQuery = useCategories();
  const categories = (categoriesQuery.data ?? []) as Category[];
  const markets = marketsQuery.data ?? [];
  const selectedMarket = markets.find((market) => market.id === selectedMarketId);

  const visibleCategories = activeSlug ? categories.filter((c) => c.slug === activeSlug) : categories;

  const productQueries = useQueries({
    queries: visibleCategories.map((category) => ({
      queryKey: ["products", { market: selectedMarket?.slug, category: category.slug, search, page_size: PAGE_SIZE }],
      queryFn: () =>
        catalogApi.products({
          market: selectedMarket!.slug,
          category: category.slug,
          search: search || undefined,
          page_size: PAGE_SIZE,
        }),
      enabled: !!selectedMarket && !!categoriesQuery.data,
    })),
  });

  const sections = useMemo(
    () =>
      visibleCategories
        .map((category, i) => ({ category, data: productQueries[i]?.data }))
        .filter((s) => (s.data?.count ?? 0) > 0),
    [visibleCategories, productQueries],
  );

  const anyLoading = marketsQuery.isLoading || categoriesQuery.isLoading || productQueries.some((q) => q.isLoading);
  const anyError = marketsQuery.isError || categoriesQuery.isError || productQueries.some((q) => q.isError);

  const handleMarketChange = async (value: string) => {
    const nextMarketId = Number(value);
    if (!Number.isInteger(nextMarketId) || nextMarketId === selectedMarketId) return;
    if (selectedMarketId !== null && lists.some((list) => list.items.length > 0)) {
      toast({
        title: "Vacía tus listas antes de cambiar de mercado",
        description: "Así evitamos mezclar productos de distintos mercados.",
        variant: "destructive",
      });
      return;
    }
    setSwitchingMarket(true);
    try {
      if (tokens) {
        const cart = await cartApi.setMarket(nextMarketId);
        queryClient.setQueryData(["cart"], cart);
      }
      setSelectedMarketId(nextMarketId);
      setActiveSlug(null);
      setSearch("");
    } catch (error) {
      toast({
        title: "No se pudo cambiar de mercado",
        description: getApiErrorMessage(error),
        variant: "destructive",
      });
    } finally {
      setSwitchingMarket(false);
    }
  };

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 pb-24 pt-6">
      <header className="rounded-2xl bg-pangea-green px-6 py-8 text-white sm:px-10">
        <p className="text-sm font-medium text-pangea-lavender-light">Supermercado mayorista</p>
        <h1 className="font-serif text-3xl font-bold sm:text-4xl">Bienvenidos a Pangea</h1>
        <p className="mt-2 max-w-xl text-sm text-white/90">
          Abastece tu catering o restaurante. Busca y agrega productos, o pásanos la lista de la cocinera: sube tu Excel
          o díctala con el micrófono, y la convertimos en tu pedido.
        </p>
        {selectedMarket && <p className="mt-4 text-sm font-semibold">Mercado seleccionado: {selectedMarket.name}</p>}
      </header>

      {markets.length > 0 && !selectedMarket && (
        <section className="rounded-xl border border-border bg-card p-5">
          <h2 className="font-serif text-xl font-semibold">¿En qué mercado vas a comprar?</h2>
          <p className="mt-1 text-sm text-muted-foreground">Selecciona un mercado para ver su catálogo.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            {markets.map((market) => (
              <Button key={market.id} disabled={switchingMarket} onClick={() => handleMarketChange(String(market.id))}>
                {market.name}
              </Button>
            ))}
          </div>
        </section>
      )}

      {markets.length === 0 && !marketsQuery.isLoading && !marketsQuery.isError && (
        <EmptyState title="No hay mercados disponibles" description="Pídele al administrador que active un mercado." />
      )}

      <div className="sticky top-16 z-30 -mx-4 flex flex-col gap-3 bg-background/95 px-4 py-3 backdrop-blur sm:top-[4.5rem]">
        {selectedMarket && (
          <div className="flex items-center gap-3">
            <span className="text-sm font-medium">Mercado</span>
            <Select value={String(selectedMarket.id)} onValueChange={handleMarketChange} disabled={switchingMarket}>
              <SelectTrigger className="w-52 bg-white">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {markets.map((market) => (
                  <SelectItem key={market.id} value={String(market.id)}>
                    {market.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        )}
        {selectedMarket && (
          <>
            <SearchBar value={search} onChange={setSearch} />
            <div className="flex items-center justify-between gap-3">
              <ListPicker />
            </div>
            <CategoryNav categories={categories} activeSlug={activeSlug} onSelect={setActiveSlug} />
          </>
        )}
      </div>

      {anyLoading && <LoadingState label="Cargando catálogo…" />}
      {anyError && <ErrorState message="No pudimos cargar el catálogo. Intenta de nuevo." />}

      {!anyLoading && !anyError && selectedMarket && sections.length === 0 && (
        <EmptyState title="No encontramos productos" description="Prueba con otra búsqueda o categoría." />
      )}

      {!anyLoading &&
        !anyError &&
        sections.map(({ category, data }) => (
          <CategoryTable
            key={category.id}
            categoryName={category.name}
            categorySlug={category.slug}
            products={data!.results}
            totalCount={data!.count}
          />
        ))}
    </div>
  );
}
