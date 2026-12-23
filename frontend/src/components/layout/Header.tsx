import { Link, useNavigate } from "react-router-dom";
import { ShoppingBag, User2 } from "lucide-react";
import { useAuthStore } from "@/stores/auth-store";
import { useLogout } from "@/features/auth/hooks";
import { CartButton } from "@/features/cart/components/CartButton";
import { Button } from "@/components/ui/button";

export function Header() {
  const user = useAuthStore((s) => s.user);
  const isSupplier = useAuthStore((s) => s.isSupplier);
  const logout = useLogout();
  const navigate = useNavigate();

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3">
        <Link to="/" className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-pangea-green text-pangea-lavender">
            <ShoppingBag className="h-4 w-4" />
          </span>
          <span className="font-serif text-lg font-bold text-pangea-green-dark">Pangea</span>
        </Link>

        <nav className="hidden items-center gap-4 text-sm font-medium text-muted-foreground sm:flex">
          <Link to="/" className="hover:text-foreground">
            Catálogo
          </Link>
          {user && (
            <Link to="/pedidos" className="hover:text-foreground">
              Mis pedidos
            </Link>
          )}
          {isSupplier && (
            <Link to="/proveedor/precios" className="hover:text-foreground">
              Mis precios
            </Link>
          )}
        </nav>

        <div className="flex items-center gap-2">
          {!isSupplier && <CartButton />}
          {user ? (
            <Button variant="ghost" size="sm" onClick={() => logout.mutate()} className="gap-1.5">
              <User2 className="h-4 w-4" /> Salir
            </Button>
          ) : (
            <Button size="sm" onClick={() => navigate("/iniciar-sesion")}>
              Ingresar
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}
