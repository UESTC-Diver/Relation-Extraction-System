import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    // 不靠抬高阈值藏体积警告；按路由、图表库与 three.js 自然分包后各自低于该值。
    // Element Plus 整套注册只在 /app 动态加载（见 main.js），首页不下载它；
    // three.js 只在首页动态 import('../landing/orbitScene') 时加载，单独成块便于长期缓存。
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/three')) return 'three'
          return undefined
        },
      },
    },
  },
})
