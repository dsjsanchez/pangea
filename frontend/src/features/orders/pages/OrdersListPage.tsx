import { Link } from "react-router-dom";
import { useOrders } from "../hooks";
import { ORDER_STATUS_LABEL } from "../api";
import { LoadingState, ErrorState, EmptyState } from "@/components/feedback/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { formatMoney, formatDateTime } from "@/lib/utils";

export default function OrdersListPage() {
  const ordersQuery = useOrders();

  if (ordersQuery.isLoading) return <LoadingState label="Cargando pedidos…" />;
  if (ordersQuery.isError) return <ErrorState onRetry={() => ordersQuery.refetch()} />;

  const orders = ordersQuery.data?.results ?? [];
  if (orders.length === 0) return <EmptyState title="Todavía no tienes pedidos" description="Explora el catálogo para empezar." />;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-3 px-4 py-8">
      <h1 className="font-serif text-2xl font-bold">Mis pedidos</h1>
      {orders.map((order) => (
        <Link key={order.id} to={`/pedidos/${order.id}`}>
          <Card className="transition-colors hover:bg-muted/40">
            <CardContent className="flex items-center justify-between py-4">
              <div>
                <p className="font-medium">Pedido #{order.id.slice(0, 8)}</p>
                <p className="text-xs text-muted-foreground">{formatDateTime(order.created_at)}</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="font-medium tabular-nums">{formatMoney(order.total)}</span>
                <Badge variant="outline">{ORDER_STATUS_LABEL[order.status]}</Badge>
              </div>
            </CardContent>
          </Card>
        </Link>
      ))}
    </div>
  );
}
