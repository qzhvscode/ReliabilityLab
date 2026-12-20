import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

const createProxyOption = () => ({
  target: 'http://127.0.0.1:' + (process.env.RLAB_DEMO_API_PORT ?? '8000'),
  changeOrigin: true,
  bypass(req: any) {
    if (req.headers.accept?.includes('text/html')) {
      return '/index.html';
    }
  },
  configure(proxy: any) {
    proxy.on('error', (_err: any, _req: any, res: any) => {
      if (!res.headersSent && typeof res.writeHead === 'function') {
        res.writeHead(502, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ detail: 'Backend service offline' }));
      }
    });
  },
});

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom', 'react-router-dom', '@tanstack/react-query'],
          echarts: ['echarts'],
        },
      },
    },
  },
  server: {
    port: Number(process.env.RLAB_DEMO_WEB_PORT ?? 5173),
    strictPort: !!process.env.RLAB_DEMO_WEB_PORT,
    proxy: {
      '/health': createProxyOption(),
      '/datasets': createProxyOption(),
      '/models': createProxyOption(),
      '/custom-models': createProxyOption(),
      '/model-catalog': createProxyOption(),
      '/experiments': createProxyOption(),
      '/experiment-jobs': createProxyOption(),
      '/annotations': createProxyOption(),
      '/export/talk': createProxyOption(),
      '/survey': createProxyOption(),
      '/simulation-jobs': createProxyOption(),
      '/assistant': createProxyOption(),
    },
  },
});
