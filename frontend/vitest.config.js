import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// ## Separate from vite.config.js on purpose: that file only shapes the
// // production build (outDir into backend/spa), and keeping test config out of
// ## it means `vite build` never has to know about the test runner.
export default defineConfig({
  plugins: [react()],
  test: {
    // ## Default to node: the logic under test is pure (money, dates, roles,
    // ## retry policy). Files that need a DOM opt in with a
    // ## `// @vitest-environment jsdom` docblock, so jsdom only loads there.
    environment: "node",
    include: ["src/**/*.{test,spec}.{js,jsx}"],
    clearMocks: true,
    restoreMocks: true,
  },
});
