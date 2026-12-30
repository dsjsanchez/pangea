export interface Category {
  id: number;
  name: string;
  slug: string;
  parent: number | null;
}

export interface Store {
  id: number;
  name: string;
  slug: string;
}

export interface Market {
  id: number;
  name: string;
  slug: string;
  latitude: string | null;
  longitude: string | null;
}

export interface CategoryRef {
  id: number;
  name: string;
  slug: string;
}

/** Una unidad de venta habilitada por el administrador para el producto, con el precio
 * que fijó el proveedor curado (puede haber varias unidades, cada una con su propio precio). */
export interface ProductUnitPrice {
  product_unit_id: number;
  sale_unit_id: number;
  name: string;
  factor: number;
  price: string;
  available: boolean;
}

/** Un producto tal como lo ve el comprador: un único proveedor (ya curado por el administrador),
 * que puede vender en varias unidades de venta, cada una con su propio precio. */
export interface Product {
  id: number;
  name: string;
  brand: string;
  barcode: string;
  image: string | null;
  category: CategoryRef | null;
  market_id: number;
  offer_id: number | null;
  units: ProductUnitPrice[];
  price: string | null;
  provider_name: string | null;
  available: boolean;
  description?: string;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ProductFilters {
  market: string;
  search?: string;
  category?: string;
  min_price?: string;
  max_price?: string;
  in_stock?: boolean;
  ordering?: "name" | "-name" | "price" | "-price" | "newest";
  page?: number;
  page_size?: number;
}
