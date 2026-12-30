import { useParams } from "react-router-dom";
import { useOrder, useCancelOrder } from "../hooks";
import { ORDER_STATUS_LABEL } from "../api";
import { LoadingState, ErrorState } from "@/components/feedback/states";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatMoney, formatDateTime } from "@/lib/utils";
import { PaymentPanel } from "@/features/payments/components/PaymentPanel";

export default function OrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const orderQuery = useOrder(id);
  const cancelOrder = useCancelOrder();

  if (orderQuery.isLoading) return <LoadingState label="Cargando pedido…" />;
  if (orderQuery.isError || !orderQuery.data) return <ErrorState onRetry={() => orderQuery.refetch()} />;

  const order = orderQuery.data;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
      <div className="flex items-center justify-between">
        <h1 className="font-serif text-2xl font-bold">Pedido #{order.id.slice(0, 8)}</h1>
        <Badge variant="outline">{ORDER_STATUS_LABEL[order.status]}</Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Productos</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2">
          {order.items.map((item) => (
            <div key={item.id} className="flex items-center justify-between text-sm">
              <div>
                <p className="font-medium">{item.product_name}</p>
                <p className="text-xs text-muted-foreground">
                  {item.quantity} × {formatMoney(item.unit_price)} · {item.provider_name}
                </p>
              </div>
              <span className="font-medium tabular-nums">{formatMoney(item.line_total)}</span>
            </div>
          ))}
          <div className="mt-2 flex justify-between border-t border-border pt-2 text-base font-semibold">
            <span>Total</span>
            <span>{formatMoney(order.total)}</span>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Entrega</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          <p>{order.shipping.address_line}</p>
          <p>{order.shipping.city}</p>
          {order.shipping.reference && <p>{order.shipping.reference}</p>}
          {order.delivery_requires_truck && (
            <p>Envío en camión · Recargo: {formatMoney(order.delivery_truck_surcharge)}</p>
          )}
        </CardContent>
      </Card>

      {order.status === "PENDING_PAYMENT" && <PaymentPanel orderId={order.id} />}

      {["PENDING_PAYMENT"].includes(order.status) && (
        <Button
          variant="outline"
          className="self-start"
          disabled={cancelOrder.isPending}
          onClick={() => cancelOrder.mutate({ id: order.id })}
        >
          Cancelar pedido
        </Button>
      )}

      <p className="text-xs text-muted-foreground">Creado {formatDateTime(order.created_at)}</p>
    </div>
  );
}
