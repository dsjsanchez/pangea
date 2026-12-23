import { useEffect, useRef, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { LoadingState } from "@/components/feedback/states";
import { usePayments, useCreatePayment, useUploadReceipt } from "../hooks";
import { formatMoney } from "@/lib/utils";

export function PaymentPanel({ orderId }: { orderId: string }) {
  const paymentsQuery = usePayments(orderId);
  const createPayment = useCreatePayment(orderId);
  const uploadReceipt = useUploadReceipt(orderId);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [requested, setRequested] = useState(false);

  const attempt = paymentsQuery.data?.[0];

  useEffect(() => {
    if (!paymentsQuery.isLoading && paymentsQuery.data?.length === 0 && !requested) {
      setRequested(true);
      createPayment.mutate();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paymentsQuery.isLoading, paymentsQuery.data]);

  if (paymentsQuery.isLoading || createPayment.isPending) return <LoadingState label="Generando instrucciones de pago…" />;
  if (!attempt) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Transferencia bancaria</CardTitle>
        <CardDescription>
          Monto a transferir: <strong>{formatMoney(attempt.amount)}</strong>
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <pre className="whitespace-pre-wrap rounded-lg bg-muted p-3 text-sm">{attempt.instructions}</pre>

        <div className="flex items-center gap-2">
          <span className="text-sm text-muted-foreground">Estado del pago:</span>
          <Badge variant={attempt.status === "SUCCEEDED" ? "success" : "outline"}>{attempt.status}</Badge>
        </div>

        {attempt.receipt ? (
          <p className="text-sm text-emerald-700">
            Comprobante enviado. Un administrador confirmará tu pago pronto.
          </p>
        ) : (
          <div className="flex flex-col gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) uploadReceipt.mutate({ paymentId: attempt.id, file });
              }}
            />
            <Button variant="secondary" onClick={() => fileInputRef.current?.click()} disabled={uploadReceipt.isPending}>
              {uploadReceipt.isPending ? "Subiendo comprobante…" : "Subir comprobante de transferencia"}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
