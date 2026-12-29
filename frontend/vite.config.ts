import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [tailwindcss()],
  build: {
    outDir: '../src/planja/static',
    emptyOutDir: true,
    // Standalone exports embed the app as one script and one stylesheet.
    rollupOptions: { output: { inlineDynamicImports: true } },
    chunkSizeWarningLimit: 750,
  },
})
