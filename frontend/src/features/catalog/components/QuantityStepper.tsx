import { Minus, Plus } from "lucide-react";
import { Input } from "@/components/ui/input";

export function QuantityStepper({
  quantity,
  onChange,
  max,
}: {
  quantity: number;
  onChange: (quantity: number) => void;
  max?: number;
}) {
  const clamp = (n: number) => Math.max(0, max !== undefined ? Math.min(n, max) : n);

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={() => onChange(clamp(quantity - 1))}
        className="flex h-7 w-7 items-center justify-center rounded-md bg-pangea-lavender-light text-pangea-green-dark hover:bg-pangea-lavender disabled:opacity-40"
        disabled={quantity <= 0}
        aria-label="Disminuir cantidad"
      >
        <Minus className="h-3.5 w-3.5" />
      </button>
      <Input
        type="number"
        min={0}
        max={max}
        value={quantity}
        onChange={(e) => onChange(clamp(Number(e.target.value) || 0))}
        className="h-8 w-14 px-1 text-center"
      />
      <button
        type="button"
        onClick={() => onChange(clamp(quantity + 1))}
        className="flex h-7 w-7 items-center justify-center rounded-md bg-pangea-lavender-light text-pangea-green-dark hover:bg-pangea-lavender disabled:opacity-40"
        disabled={max !== undefined && quantity >= max}
        aria-label="Aumentar cantidad"
      >
        <Plus className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
