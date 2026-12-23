export interface SupplierStore {
  id: number;
  name: string;
  slug: string;
  status: string;
  created_at: string;
}

/** Una unidad de venta habilitada por el administrador para el producto; `price` es null
 * si este proveedor todavía no ha fijado un precio para ella. */
export interface SupplierUnitPrice {
  product_unit_id: number;
  sale_unit_id: number;
  name: string;
  factor: number;
  price: string | null;
  is_active: boolean;
}

/** Una fila = un producto propio del proveedor; puede venderse en varias unidades (unit_prices). */
export interface SupplierOffer {
  id: number;
  product_id: number;
  name: string;
  brand: string;
  barcode: string;
  category: string | null;
  supplier_sku: string;
  unit_prices: SupplierUnitPrice[];
  stock: number;
  is_active: boolean;
  is_provisional: boolean;
  is_selected: boolean;
  updated_at: string;
}

export interface SupplierOfferCreateInput {
  name: string;
  brand?: string;
  barcode?: string;
  description?: string;
  category_slug?: string;
  supplier_sku?: string;
  price: string;
  stock?: number;
}

export interface SupplierOfferUpdateInput {
  unit_prices?: { product_unit: number; price: string }[];
  stock?: number;
  is_active?: boolean;
}
