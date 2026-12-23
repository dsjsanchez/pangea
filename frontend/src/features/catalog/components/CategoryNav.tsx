import { useRef } from "react";
import { cn } from "@/lib/utils";
import type { Category } from "@/types/catalog";

export function CategoryNav({
  categories,
  activeSlug,
  onSelect,
}: {
  categories: Category[];
  activeSlug: string | null;
  onSelect: (slug: string | null) => void;
}) {
  const scrollerRef = useRef<HTMLDivElement>(null);

  return (
    <div
      ref={scrollerRef}
      className="no-scrollbar flex items-center gap-2 overflow-x-auto border-b border-border pb-2"
    >
      <button
        onClick={() => onSelect(null)}
        className={cn(
          "shrink-0 rounded-full px-4 py-1.5 text-sm font-medium transition-colors",
          activeSlug === null ? "bg-pangea-green text-white" : "bg-muted text-muted-foreground hover:bg-pangea-lavender-light",
        )}
      >
        Todas
      </button>
      {categories.map((c) => (
        <button
          key={c.id}
          onClick={() => onSelect(c.slug)}
          className={cn(
            "shrink-0 rounded-full px-4 py-1.5 text-sm font-medium transition-colors",
            activeSlug === c.slug ? "bg-pangea-green text-white" : "bg-muted text-muted-foreground hover:bg-pangea-lavender-light",
          )}
        >
          {c.name}
        </button>
      ))}
    </div>
  );
}
