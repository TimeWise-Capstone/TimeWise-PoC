import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Enable automatic demo authentication only in local development.
// Never expose the demo token through VITE_ environment variables.
const isLocalDemo =
  process.env.TIMEWISE_ENVIRONMENT === "development" &&
  process.env.TIMEWISE_AUTH_MODE === "local-demo";

export default defineConfig({
  plugins: [react()],

  // Only a true/false flag reaches the browser, never the token.
  // It is false in production builds and CI, so Auth0 stays required.
  define: {
    __TIMEWISE_LOCAL_DEMO__: JSON.stringify(isLocalDemo),
  },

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
