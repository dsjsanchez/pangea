import { create } from "zustand";
import { persist } from "zustand/middleware";
import { createUuid } from "@/lib/uuid";

/**
 * Listas de compra locales (borrador antes de confirmar el carrito del backend).
 * Permiten armar varias listas (p. ej. "Lista 1", "Catering sábado") y elegir
 * cuál enviar al carrito real del servidor al momento de cotizar/comprar.
 * Cada línea se identifica por (offerId, productUnitId): un mismo producto puede
 * agregarse en más de una unidad de venta (ej. 2 Sacos y 1 Quintal).
 */
export interface DraftListItem {
  offerId: number;
  productUnitId: number;
  productId: number;
  name: string;
  unitName: string;
  price: string;
  quantity: number;
}

export interface DraftList {
  id: string;
  name: string;
  items: DraftListItem[];
}

interface ListsState {
  lists: DraftList[];
  activeListId: string;
  createList: (name?: string) => string;
  renameList: (id: string, name: string) => void;
  removeList: (id: string) => void;
  setActiveList: (id: string) => void;
  setQuantity: (listId: string, offerId: number, productUnitId: number, quantity: number) => void;
  upsertItem: (listId: string, item: DraftListItem) => void;
  clearList: (listId: string) => void;
}

function freshList(name: string): DraftList {
  return { id: createUuid(), name, items: [] };
}

export const useListsStore = create<ListsState>()(
  persist(
    (set, get) => {
      const initial = freshList("Lista 1");
      return {
        lists: [initial],
        activeListId: initial.id,
        createList: (name) => {
          const list = freshList(name ?? `Lista ${get().lists.length + 1}`);
          set((s) => ({ lists: [...s.lists, list], activeListId: list.id }));
          return list.id;
        },
        renameList: (id, name) =>
          set((s) => ({ lists: s.lists.map((l) => (l.id === id ? { ...l, name } : l)) })),
        removeList: (id) =>
          set((s) => {
            const remaining = s.lists.filter((l) => l.id !== id);
            const lists = remaining.length ? remaining : [freshList("Lista 1")];
            const activeListId = s.activeListId === id ? lists[0].id : s.activeListId;
            return { lists, activeListId };
          }),
        setActiveList: (id) => set({ activeListId: id }),
        setQuantity: (listId, offerId, productUnitId, quantity) =>
          set((s) => ({
            lists: s.lists.map((l) => {
              if (l.id !== listId) return l;
              const match = (i: DraftListItem) => i.offerId === offerId && i.productUnitId === productUnitId;
              if (quantity <= 0) return { ...l, items: l.items.filter((i) => !match(i)) };
              const exists = l.items.some(match);
              const items = exists ? l.items.map((i) => (match(i) ? { ...i, quantity } : i)) : l.items;
              return { ...l, items };
            }),
          })),
        upsertItem: (listId, item) =>
          set((s) => ({
            lists: s.lists.map((l) => {
              if (l.id !== listId) return l;
              const match = (i: DraftListItem) => i.offerId === item.offerId && i.productUnitId === item.productUnitId;
              const exists = l.items.find(match);
              if (!exists) return { ...l, items: [...l.items, item] };
              return { ...l, items: l.items.map((i) => (match(i) ? item : i)) };
            }),
          })),
        clearList: (listId) =>
          set((s) => ({ lists: s.lists.map((l) => (l.id === listId ? { ...l, items: [] } : l)) })),
      };
    },
    { name: "pangea-lists-v2" },
  ),
);
