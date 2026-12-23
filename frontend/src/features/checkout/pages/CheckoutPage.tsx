import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAddresses, useCreateAddress } from "@/features/addresses/hooks";
import { useQuote, useCreateOrder } from "@/features/orders/hooks";
import { LoadingState, EmptyState } from "@/components/feedback/states";
import { formatMoney, cn } from "@/lib/utils";

export default function CheckoutPage() {
  const navigate = useNavigate();
  const addressesQuery = useAddresses();
  const createAddress = useCreateAddress();
  const quote = useQuote();
  const createOrder = useCreateOrder();

  const [selectedAddressId, setSelectedAddressId] = useState<number | null>(null);
  const [showNewAddress, setShowNewAddress] = useState(false);
  const [newAddress, setNewAddress] = useState({ address_line: "", city: "", reference: "" });
  const [idempotencyKey] = useState(() => crypto.randomUUID());

  const addresses = addressesQuery.data ?? [];

  const handleQuote = (addressId: number) => {
    setSelectedAddressId(addressId);
    quote.mutate(addressId);
  };

  const handleConfirm = async () => {
    if (!quote.data) return;
    const order = await createOrder.mutateAsync({ quoteId: quote.data.id, idempotencyKey });
    navigate(`/pedidos/${order.id}`);
  };

  if (addressesQuery.isLoading) return <LoadingState label="Cargando direcciones…" />;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
      <h1 className="font-serif text-2xl font-bold">Checkout</h1>

      <Card>
        <CardHeader>
          <CardTitle>Dirección de entrega</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {addresses.length === 0 && !showNewAddress && (
            <EmptyState
              title="No tienes direcciones guardadas"
              description="Agrega una para continuar."
              action={
                <Button size="sm" onClick={() => setShowNewAddress(true)}>
                  Agregar dirección
                </Button>
              }
            />
          )}
          {addresses.map((a) => (
            <button
              key={a.id}
              onClick={() => handleQuote(a.id)}
              className={cn(
                "rounded-lg border p-3 text-left text-sm transition-colors",
                selectedAddressId === a.id ? "border-pangea-green bg-pangea-lavender-light" : "border-border hover:bg-muted",
              )}
            >
              <p className="font-medium">{a.address_line}</p>
              <p className="text-muted-foreground">
                {a.city}
                {a.reference ? ` · ${a.reference}` : ""}
              </p>
            </button>
          ))}
          {!showNewAddress && addresses.length > 0 && (
            <Button variant="outline" size="sm" className="self-start" onClick={() => setShowNewAddress(true)}>
              Nueva dirección
            </Button>
          )}
          {showNewAddress && (
            <form
              className="flex flex-col gap-3 rounded-lg border border-border p-3"
              onSubmit={async (e) => {
                e.preventDefault();
                const created = await createAddress.mutateAsync(newAddress);
                setShowNewAddress(false);
                handleQuote(created.id);
              }}
            >
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="address_line">Dirección</Label>
                <Input
                  id="address_line"
                  required
                  value={newAddress.address_line}
                  onChange={(e) => setNewAddress((s) => ({ ...s, address_line: e.target.value }))}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="city">Ciudad</Label>
                <Input id="city" required value={newAddress.city} onChange={(e) => setNewAddress((s) => ({ ...s, city: e.target.value }))} />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="reference">Referencia</Label>
                <Input id="reference" value={newAddress.reference} onChange={(e) => setNewAddress((s) => ({ ...s, reference: e.target.value }))} />
              </div>
              <Button type="submit" disabled={createAddress.isPending}>
                Guardar y cotizar
              </Button>
            </form>
          )}
        </CardContent>
      </Card>

      {quote.isPending && <LoadingState label="Calculando cotización…" />}

      {quote.data && (
        <Card>
          <CardHeader>
            <CardTitle>Resumen</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>{formatMoney(quote.data.subtotal)}</span>
            </div>
            <div className="flex justify-between">
              <span>Impuestos</span>
              <span>{formatMoney(quote.data.tax_total)}</span>
            </div>
            <div className="flex justify-between">
              <span>Entrega</span>
              <span>{formatMoney(quote.data.delivery_fee)}</span>
            </div>
            <div className="flex justify-between border-t border-border pt-2 text-base font-semibold">
              <span>Total</span>
              <span>{formatMoney(quote.data.total)}</span>
            </div>
            <Button size="lg" className="mt-2" disabled={createOrder.isPending} onClick={handleConfirm}>
              {createOrder.isPending ? "Confirmando pedido…" : "Confirmar pedido"}
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
