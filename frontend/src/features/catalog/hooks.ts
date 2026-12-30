import { useQuery } from "@tanstack/react-query";
import { catalogApi, unwrapList } from "./api";
import type { ProductFilters } from "@/types/catalog";

export function useMarkets() {
  return useQuery({
    queryKey: ["markets"],
    queryFn: () => catalogApi.markets().then(unwrapList),
    staleTime: 5 * 60_000,
  });
}

export function useCategories() {
  return useQuery({
    queryKey: ["categories"],
    queryFn: () => catalogApi.categories().then(unwrapList),
    staleTime: 5 * 60_000,
  });
}

export function useStores() {
  return useQuery({
    queryKey: ["stores"],
    queryFn: () => catalogApi.stores().then(unwrapList),
    staleTime: 5 * 60_000,
  });
}

export function useProducts(filters: ProductFilters) {
  return useQuery({
    queryKey: ["products", filters],
    queryFn: () => catalogApi.products(filters),
    placeholderData: (prev) => prev,
  });
}
