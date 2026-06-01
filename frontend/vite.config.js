import { defineConfig } from 'vite';
import { resolve } from 'path';

export default defineConfig({
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
        customer: resolve(__dirname, 'customer.html'),
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      // Proxy /api/invoke to the AgentCore local dev server.
      // `agentcore dev` runs on port 8081 and requires the X-Agentcore-Local header.
      '/api/invoke': {
        target: 'http://localhost:8081',
        changeOrigin: true,
        rewrite: (path) => '/invocations',
        headers: {
          'X-Agentcore-Local': 'true',
        },
      },
    },
  },
});
