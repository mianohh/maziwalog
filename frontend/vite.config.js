import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // ## Built inside backend/ (the Render rootDir): Render only uploads the
    // ## rootDir subtree to the runtime instance, so output outside backend/
    // ## would pass the build guard yet never reach the server that serves it.
    outDir: '../backend/spa',
    emptyOutDir: true,
  },
})
