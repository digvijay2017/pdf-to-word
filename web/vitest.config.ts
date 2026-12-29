import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@": new URL("./src", import.meta.url).pathname.replace(/^\/([A-Z]:)/i, "$1") } },
  test: { include: ["src/**/*.spec.ts"] },
});
