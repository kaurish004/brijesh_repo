import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [
    react(),
    {
      name: 'local-api-port',
      enforce: 'pre',
      transform(code, id) {
        if (id.includes('/src/')) {
          return code.replaceAll(
            'http://127.0.0.1:8000',
            'http://127.0.0.1:8001'
          )
        }
      },
    },
  ],
  server: {
    host: '127.0.0.1',
    port: 5174,
    strictPort: true,
  },
})