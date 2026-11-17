import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Enable automatic demo authentication only in local development.
// Never expose the demo token through VITE_ environment variables.
const isLocalDemo =
  process.env.TIMEWISE_ENVIRONMENT === "development" &&
  process.env.TIMEWISE_AUTH_MODE === "local-demo";

export default defineConfig({
  plugins: [react()],

  server: {
    // Keep the authenticated development proxy on this computer.
    host: "127.0.0.1",

    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,

        configure(proxy) {
          proxy.on("proxyReq", (proxyReq) => {
            const token = process.env.TIMEWISE_DEMO_TOKEN;

            if (
              isLocalDemo &&
              typeof token === "string" &&
              token.length >= 32
            ) {
              proxyReq.setHeader("Authorization", `Bearer ${token}`);
            }
          });
        },
      },
    },
  },
});
