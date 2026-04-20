import { defineConfig } from 'vite'

export default defineConfig({
  root: '.',          // index.html 在项目根目录
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:17777',
        changeOrigin: true,
      },
    },
  },
})
