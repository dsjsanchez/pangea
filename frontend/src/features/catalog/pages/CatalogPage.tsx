import { useMemo, useState } from "react";
import { useQueries } from "@tanstack/react-query";
import { catalogApi } from "../api";
import { useCategories } from "../hooks";
import { SearchBar } from "../components/SearchBar";
import { CategoryNav } from "../components/CategoryNav";
import { CategoryTable } from "../components/CategoryTable";
import { LoadingState, ErrorState, EmptyState } from "@/components/feedback/states";
import { ListPicker } from "@/features/lists/components/ListPicker";
import type { Category } from "@/types/catalog";

const PAGE_SIZE = 100;

export default function CatalogPage() {
  const [search, setSearch] = useState("");
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const categoriesQuery = useCategories();
  const categories = (categoriesQuery.data ?? []) as Category[];

  const visibleCategories = activeSlug ? categories.filter((c) => c.slug === activeSlug) : categories;

  const productQueries = useQueries({
    queries: visibleCategories.map((category) => ({
      queryKey: ["products", { category: category.slug, search, page_size: PAGE_SIZE }],
      queryFn: () => catalogApi.products({ category: category.slug, search: search || undefined, page_size: PAGE_SIZE }),
      enabled: !!categoriesQuery.data,
    })),
  });

  const sections = useMemo(
    () =>
      visibleCategories
        .map((category, i) => ({ category, data: productQueries[i]?.data }))
        .filter((s) => (s.data?.count ?? 0) > 0),
    [visibleCategories, productQueries],
  );

  const anyLoading = categoriesQuery.isLoading || productQueries.some((q) => q.isLoading);
  const anyError = categoriesQuery.isError || productQueries.some((q) => q.isError);

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 pb-24 pt-6">
      <header className="rounded-2xl bg-pangea-green px-6 py-8 text-white sm:px-10">
        <p className="text-sm font-medium text-pangea-lavender-light">Supermercado mayorista</p>
        <h1 className="font-serif text-3xl font-bold sm:text-4xl">Bienvenidos a Pangea</h1>
        <p className="mt-2 max-w-xl text-sm text-white/90">
          Abastece tu catering o restaurante. Busca y agrega productos, o pásanos la lista de la cocinera: sube tu Excel
          o díctala con el micrófono, y la convertimos en tu pedido.
        </p>
      </header>

      <div className="sticky top-16 z-30 -mx-4 flex flex-col gap-3 bg-background/95 px-4 py-3 backdrop-blur sm:top-[4.5rem]">
        <SearchBar value={search} onChange={setSearch} />
        <div className="flex items-center justify-between gap-3">
          <ListPicker />
        </div>
        <CategoryNav categories={categories} activeSlug={activeSlug} onSelect={setActiveSlug} />
      </div>

      {anyLoading && <LoadingState label="Cargando catálogo…" />}
      {anyError && <ErrorState message="No pudimos cargar el catálogo. Intenta de nuevo." />}

      {!anyLoading && !anyError && sections.length === 0 && (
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
