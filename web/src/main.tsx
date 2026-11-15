import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { App } from './App';
import './styles/parchment.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 5000,
    },
  },
});

async function prepareApp() {
  if (import.meta.env.VITE_MOCK === 'true') {
    const { worker } = await import('./mocks/browser');
    await worker.start({
      onUnhandledRequest: 'bypass',
    });
    return;
  }

  // 开发环境下探测后端健康状态，若后端未就绪则自动降级启用 MSW 模拟，保证用户开箱即可查看完整效果
  if (import.meta.env.DEV) {
    try {
      const res = await fetch('/health', { signal: AbortSignal.timeout(800) });
      if (!res.ok && res.status !== 503) {
        throw new Error('Backend not available');
      }
    } catch {
      const { worker } = await import('./mocks/browser');
      await worker.start({
        onUnhandledRequest: 'bypass',
      });
      console.info('[ReliabilityLab] 后端服务未连接，已自动启动 MSW 模拟数据服务');
    }
  }
}

prepareApp().then(() => {
  ReactDOM.createRoot(document.getElementById('root')!).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <App />
        </BrowserRouter>
      </QueryClientProvider>
    </React.StrictMode>
  );
});
