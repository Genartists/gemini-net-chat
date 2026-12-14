import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  devtools: {
    apply: 'serve',
  },
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        fetch: globalThis.fetch,
        fetchOptions: {
          onBeforeRequest: (requestOptions) => {
            if (requestOptions.headers instanceof Headers) {
              requestOptions.headers.delete('connection')
            }
          },
        },
      },
    },
  },
})
