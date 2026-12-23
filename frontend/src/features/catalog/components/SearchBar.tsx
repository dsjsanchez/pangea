import { Search, Mic, Paperclip } from "lucide-react";
import { Input } from "@/components/ui/input";
import { toast } from "@/components/ui/use-toast";

export function SearchBar({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const notAvailable = (feature: string) =>
    toast({ title: `${feature} próximamente`, description: "Por ahora, usa la búsqueda por texto." });

  return (
    <div className="relative flex items-center">
      <Search className="pointer-events-none absolute left-3 h-4 w-4 text-muted-foreground" />
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Busca un producto, dicta o sube tu lista"
        className="h-12 rounded-xl pl-9 pr-20"
      />
      <div className="absolute right-2 flex items-center gap-1">
        <button
          type="button"
          className="rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground"
          onClick={() => notAvailable("Dictado por voz")}
          aria-label="Dictar búsqueda"
        >
          <Mic className="h-4 w-4" />
        </button>
        <button
          type="button"
          className="rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground"
          onClick={() => notAvailable("Subir lista desde Excel")}
          aria-label="Subir lista"
        >
          <Paperclip className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
