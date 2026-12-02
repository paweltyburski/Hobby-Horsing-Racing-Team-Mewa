import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// MapLibre ładuje własny worker przez import.meta.url; wstępne pakowanie przez Vite go psuje.
export default defineConfig({
  plugins: [react()],
  optimizeDeps: { exclude: ['maplibre-gl'] },
})
