import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import path from "node:path";
// https://vite.dev/config/
export default defineConfig({
    plugins: [
        react(),
        VitePWA({
            registerType: "autoUpdate",
            includeAssets: ["favicon.svg"],
            manifest: {
                name: "Pangea — Supermercado mayorista",
                short_name: "Pangea",
                description: "Abastece tu catering o restaurante con Pangea.",
                theme_color: "#1f3a2e",
                background_color: "#f4f3f8",
                display: "standalone",
                start_url: "/",
                icons: [
                    { src: "/favicon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
                    { src: "/favicon.svg", sizes: "any", type: "image/svg+xml", purpose: "maskable" },
                ],
            },
            workbox: {
                navigateFallbackDenylist: [/^\/api/, /^\/admin/],
                runtimeCaching: [
                    {
                        urlPattern: ({ url }) => url.pathname.startsWith("/api/v1/categories") || url.pathname.startsWith("/api/v1/stores"),
                        handler: "StaleWhileRevalidate",
                        options: { cacheName: "pangea-reference-data" },
                    },
                ],
            },
        }),
    ],
    resolve: {
        alias: {
            "@": path.resolve(__dirname, "./src"),
        },
    },
    server: {
        port: 5173,
        proxy: {
            "/api/v1": {
                target: process.env.VITE_API_PROXY_TARGET || "http://localhost:8000",
                changeOrigin: true,
            },
        },
    },
});
