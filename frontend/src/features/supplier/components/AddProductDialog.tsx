import { useState } from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useCategories } from "@/features/catalog/hooks";
import { useCreateSupplierOffer } from "../hooks";
import type { SupplierOfferCreateInput } from "@/types/supplier";

const EMPTY: SupplierOfferCreateInput = {
  name: "",
  brand: "",
  barcode: "",
  category_slug: "",
  supplier_sku: "",
  price: "",
  stock: 0,
};

export function AddProductDialog() {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<SupplierOfferCreateInput>(EMPTY);
  const categoriesQuery = useCategories();
  const createOffer = useCreateSupplierOffer();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await createOffer.mutateAsync({
      ...form,
      category_slug: form.category_slug || undefined,
      stock: Number(form.stock) || 0,
    });
    setForm(EMPTY);
    setOpen(false);
  };

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Trigger asChild>
        <Button size="sm" variant="secondary" className="gap-1.5">
          <Plus className="h-4 w-4" /> Agregar producto
        </Button>
      </DialogPrimitive.Trigger>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/40" />
        <DialogPrimitive.Content className="fixed left-1/2 top-1/2 z-50 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl bg-white p-6 shadow-xl">
          <DialogPrimitive.Title className="font-serif text-lg font-semibold">Publicar un nuevo producto</DialogPrimitive.Title>
          <DialogPrimitive.Description className="text-sm text-muted-foreground">
            Queda oculto para los clientes hasta que un administrador lo revise. El precio que ingreses
            se fija para la unidad de venta "Unidad"; el administrador puede habilitar otras unidades
            (cajas, sacos, quintales…) después, y podrás fijarles precio desde esta misma pantalla.
          </DialogPrimitive.Description>

          <form className="mt-4 flex flex-col gap-3" onSubmit={handleSubmit}>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="name">Nombre del producto</Label>
              <Input id="name" required value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="brand">Marca</Label>
              <Input id="brand" value={form.brand} onChange={(e) => setForm((f) => ({ ...f, brand: e.target.value }))} />
            </div>

            <div className="flex flex-col gap-1.5">
              <Label htmlFor="category">Categoría</Label>
              <Select value={form.category_slug} onValueChange={(v) => setForm((f) => ({ ...f, category_slug: v }))}>
                <SelectTrigger id="category">
                  <SelectValue placeholder="Selecciona una categoría" />
                </SelectTrigger>
                <SelectContent>
                  {categoriesQuery.data?.map((c) => (
                    <SelectItem key={c.id} value={c.slug}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="price">Precio</Label>
                <Input
                  id="price"
                  type="number"
                  step="0.01"
                  min="0"
                  required
                  value={form.price}
                  onChange={(e) => setForm((f) => ({ ...f, price: e.target.value }))}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="stock">Stock inicial</Label>
                <Input
                  id="stock"
                  type="number"
                  min="0"
                  value={form.stock}
                  onChange={(e) => setForm((f) => ({ ...f, stock: Number(e.target.value) }))}
                />
              </div>
            </div>

            <div className="mt-2 flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
                Cancelar
              </Button>
              <Button type="submit" disabled={createOffer.isPending}>
                {createOffer.isPending ? "Publicando…" : "Publicar"}
              </Button>
            </div>
          </form>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
