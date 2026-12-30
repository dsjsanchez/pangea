export interface QuoteLine {
  [key: string]: unknown;
}

export interface Quote {
  id: string;
  address_id: number;
  lines: QuoteLine[];
  currency: string;
  subtotal: string;
  tax_total: string;
  delivery_fee: string;
  delivery_truck_surcharge: string;
  delivery_requires_truck: boolean;
  total: string;
  delivery_zone: string | null;
  expires_at: string;
}

export type OrderStatus =
  | "PENDING_PAYMENT"
  | "PAID"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED"
  | "PAYMENT_REVIEW";

export interface OrderItem {
  id: number;
  offer: number;
  product_name: string;
  product_sku: string;
  product_brand: string;
  provider_name: string;
  unit: string;
  quantity: number;
  unit_price: string;
  tax_rate: string;
  tax_amount: string;
  line_total: string;
}

export interface Order {
  id: string;
  status: OrderStatus;
  currency: string;
  subtotal: string;
  tax_total: string;
  delivery_fee: string;
  delivery_truck_surcharge: string;
  delivery_requires_truck: boolean;
  total: string;
  shipping: {
    address_line: string;
    city: string;
    reference: string;
    latitude: string | null;
    longitude: string | null;
    zone: string | null;
  };
  items: OrderItem[];
  refund_status: string;
  payment_expires_at: string | null;
  paid_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  updated_at: string;
}
