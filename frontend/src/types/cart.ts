import type { Store } from "./catalog";

export interface CartItem {
  id: number;
  offer_id: number;
  product_id: number;
  product_name: string;
  product_unit_id: number;
  unit_name: string;
  store: Store;
  quantity: number;
  unit_price: string | null;
  line_total: string;
  available_stock: number;
  issues: string[];
}

export interface Cart {
  id: number;
  market_id: number;
  market_name: string;
  items: CartItem[];
  subtotal: string;
  has_issues: boolean;
}
