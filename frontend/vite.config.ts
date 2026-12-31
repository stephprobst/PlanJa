import tailwindcss from '@tailwindcss/vite'
import license from 'rollup-plugin-license'
import { defineConfig } from 'vite'

export default defineConfig({
  esbuild: { legalComments: 'inline' },
  plugins: [
    tailwindcss(),
    license({
      banner: { content: { file: 'src/excalifont/LICENSE' }, commentStyle: 'ignored' },
      thirdParty: {
        output: '../docs/licenses/frontend.txt',
        multipleVersions: true,
        allow: {
          test: '(MIT OR ISC OR BSD-3-Clause)',
          failOnUnlicensed: true,
          failOnViolation: true,
        },
      },
    }),
  ],
  build: {
    outDir: '../src/planja/static',
    emptyOutDir: true,
    // Standalone exports embed the app as one script and one stylesheet.
    rollupOptions: { output: { inlineDynamicImports: true } },
    chunkSizeWarningLimit: 750,
  },
})
