import { fileURLToPath } from "node:url";

import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// The dev server reads the auth mode and demo token from backend/.env,
// so the backend and frontend always run in the same mode. Values set
// in the terminal win over the file. Production builds ignore the file
// and use only the terminal environment.
const BACKEND_DIR = fileURLToPath(new URL("../backend", import.meta.url));

export default defineConfig(({ command, mode }) => {
  const env =
    command === "serve"
      ? loadEnv(mode, BACKEND_DIR, "TIMEWISE_")
      : process.env;

  // Enable automatic demo authentication only in local development.
  // Never expose the demo token through VITE_ environment variables.
  const isLocalDemo =
    env.TIMEWISE_ENVIRONMENT === "development" &&
    env.TIMEWISE_AUTH_MODE === "local-demo";

  return {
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
              const token = env.TIMEWISE_DEMO_TOKEN;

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
  };
});
