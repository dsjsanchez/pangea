import { createBrowserRouter } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { RequireAuth, RequireSupplier } from "./require-auth";

import CatalogPage from "@/features/catalog/pages/CatalogPage";
import LoginPage from "@/features/auth/pages/LoginPage";
import RegisterPage from "@/features/auth/pages/RegisterPage";
import CheckoutPage from "@/features/checkout/pages/CheckoutPage";
import OrdersListPage from "@/features/orders/pages/OrdersListPage";
import OrderDetailPage from "@/features/orders/pages/OrderDetailPage";
import SupplierPricingPage from "@/features/supplier/pages/SupplierPricingPage";

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { path: "/", element: <CatalogPage /> },
      { path: "/iniciar-sesion", element: <LoginPage /> },
      { path: "/registro", element: <RegisterPage /> },
      {
        path: "/checkout",
        element: (
          <RequireAuth>
            <CheckoutPage />
          </RequireAuth>
        ),
      },
      {
        path: "/pedidos",
        element: (
          <RequireAuth>
            <OrdersListPage />
          </RequireAuth>
        ),
      },
      {
        path: "/pedidos/:id",
        element: (
          <RequireAuth>
            <OrderDetailPage />
          </RequireAuth>
        ),
      },
    ],
  },
  {
    // Vista independiente, optimizada para móvil, sin el header del comprador.
    path: "/proveedor/precios",
    element: (
      <RequireSupplier>
        <SupplierPricingPage />
      </RequireSupplier>
    ),
  },
]);
