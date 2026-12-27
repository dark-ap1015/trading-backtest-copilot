import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import type { Plugin } from "vite"
import { defineConfig } from "vitest/config"
import { brand } from "./src/config/brand.ts"

/** Puts the product name into index.html, so it only lives in brand.ts. */
const brandHtml: Plugin = {
  name: "brand-html",
  transformIndexHtml: (html) =>
    html
      .replaceAll("%BRAND_NAME%", brand.name)
      .replaceAll("%BRAND_TAGLINE%", brand.tagline)
      .replaceAll("%BRAND_DESCRIPTION%", brand.description),
}

export default defineConfig({
  plugins: [react(), tailwindcss(), brandHtml],
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
})
