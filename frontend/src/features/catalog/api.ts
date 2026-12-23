import { apiClient } from "@/lib/api-client";
import type { Category, Paginated, Product, ProductFilters, Store } from "@/types/catalog";

function buildParams(filters: ProductFilters) {
  const params: Record<string, string | number | boolean> = {};
  if (filters.search) params.search = filters.search;
  if (filters.category) params.category = filters.category;
  if (filters.min_price) params.min_price = filters.min_price;
  if (filters.max_price) params.max_price = filters.max_price;
  if (filters.in_stock !== undefined) params.in_stock = filters.in_stock;
  if (filters.ordering) params.ordering = filters.ordering;
  if (filters.page) params.page = filters.page;
  if (filters.page_size) params.page_size = filters.page_size;
  return params;
}

export const catalogApi = {
  categories: () => apiClient.get<Category[] | Paginated<Category>>("/categories/").then((r) => r.data),
  stores: () => apiClient.get<Store[] | Paginated<Store>>("/stores/").then((r) => r.data),
  products: (filters: ProductFilters = {}) =>
    apiClient.get<Paginated<Product>>("/products/", { params: buildParams(filters) }).then((r) => r.data),
  product: (id: number) => apiClient.get<Product>(`/products/${id}/`).then((r) => r.data),
};

/** Normaliza respuestas que pueden venir paginadas o como lista simple. */
export function unwrapList<T>(data: T[] | Paginated<T>): T[] {
  return Array.isArray(data) ? data : data.results;
}
