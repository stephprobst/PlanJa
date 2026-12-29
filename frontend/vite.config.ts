import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [tailwindcss()],
  build: {
    outDir: '../src/planja/static',
    emptyOutDir: true,
    rollupOptions: {
      output: { manualChunks: { graph: ['@xyflow/react', '@dagrejs/dagre'] } },
    },
  },
})
