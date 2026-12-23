import { useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useListsStore } from "@/stores/lists-store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export function ListPicker() {
  const lists = useListsStore((s) => s.lists);
  const activeListId = useListsStore((s) => s.activeListId);
  const setActiveList = useListsStore((s) => s.setActiveList);
  const createList = useListsStore((s) => s.createList);
  const renameList = useListsStore((s) => s.renameList);
  const removeList = useListsStore((s) => s.removeList);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftName, setDraftName] = useState("");

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm text-muted-foreground">Estás armando:</span>
      {lists.map((list) => (
        <div
          key={list.id}
          className={cn(
            "flex items-center gap-1 rounded-full px-3 py-1.5 text-sm font-medium",
            list.id === activeListId ? "bg-pangea-green text-white" : "bg-muted text-muted-foreground",
          )}
        >
          {editingId === list.id ? (
            <Input
              autoFocus
              value={draftName}
              onChange={(e) => setDraftName(e.target.value)}
              onBlur={() => {
                if (draftName.trim()) renameList(list.id, draftName.trim());
                setEditingId(null);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") e.currentTarget.blur();
              }}
              className="h-6 w-28 bg-white px-1.5 py-0 text-xs text-foreground"
            />
          ) : (
            <button onClick={() => setActiveList(list.id)}>{list.name}</button>
          )}
          <button
            aria-label="Renombrar lista"
            onClick={() => {
              setEditingId(list.id);
              setDraftName(list.name);
            }}
          >
            <Pencil className="h-3 w-3 opacity-70" />
          </button>
          {lists.length > 1 && (
            <button aria-label="Eliminar lista" onClick={() => removeList(list.id)}>
              <Trash2 className="h-3 w-3 opacity-70" />
            </button>
          )}
        </div>
      ))}
      <Button variant="outline" size="sm" onClick={() => createList()} className="gap-1">
        <Plus className="h-3.5 w-3.5" /> Nueva lista
      </Button>
    </div>
  );
}
