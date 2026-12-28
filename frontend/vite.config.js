import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Manual vendor chunks keep the public login shell small; heavy scientific
// libraries (Three.js, charts, Leaflet) load only on the routes that use them.
function manualChunks(id) {
  if (!id.includes('node_modules')) return undefined
  if (id.includes('three') || id.includes('/@types/three')) return 'three'
  if (id.includes('recharts') || id.includes('d3-') || id.includes('victory-v')) return 'charts'
  if (id.includes('leaflet')) return 'map'
  if (
    id.includes('react-router') ||
    id.includes('react-dom') ||
    id.includes('/react/') ||
    id.includes('i18next') ||
    id.includes('axios')
  ) {
    return 'vendor'
  }
  return undefined
}

export default defineConfig({
  plugins: [react()],
  build: {
    chunkSizeWarningLimit: 650,
    rollupOptions: {
      output: { manualChunks },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.js',
    css: false,
    include: ['src/**/*.{test,spec}.{js,jsx}'],
  },
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '')
      },
      '/uploads': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  }
})
