import '@testing-library/jest-dom/vitest';
import { afterAll, afterEach, beforeAll, vi } from 'vitest';
import { configure } from '@testing-library/react';
import { server } from '../mocks/server';

// 默认 1 秒在机器繁忙时会误报
configure({ asyncUtilTimeout: 5000 });

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'bypass' });
});

afterEach(() => {
  server.resetHandlers();
});

afterAll(() => {
  server.close();
});

// Polyfill modern web stream methods on JSDOM's Blob and File prototypes so undici and MSW can parse multipart streams
interface JSDOMBlobImpl {
  _buffer?: Buffer;
}

const JSDOMBlob = window.Blob;
if (JSDOMBlob && !JSDOMBlob.prototype.stream) {
  JSDOMBlob.prototype.arrayBuffer = async function (): Promise<ArrayBuffer> {
    const syms = Object.getOwnPropertySymbols(this);
    const implSym = syms.find((s) => s.toString().includes('impl'));
    const buf = implSym
      ? (this as unknown as Record<symbol, JSDOMBlobImpl>)[implSym]?._buffer
      : null;
    if (buf) {
      const ab = new ArrayBuffer(buf.byteLength);
      new Uint8Array(ab).set(new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength));
      return ab;
    }
    return new ArrayBuffer(0);
  };

  JSDOMBlob.prototype.text = async function (): Promise<string> {
    const syms = Object.getOwnPropertySymbols(this);
    const implSym = syms.find((s) => s.toString().includes('impl'));
    const buf = implSym
      ? (this as unknown as Record<symbol, JSDOMBlobImpl>)[implSym]?._buffer
      : null;
    return buf ? buf.toString('utf-8') : '';
  };

  JSDOMBlob.prototype.stream = function () {
    const syms = Object.getOwnPropertySymbols(this);
    const implSym = syms.find((s) => s.toString().includes('impl'));
    const buf: Buffer | null = implSym
      ? (this as unknown as Record<symbol, JSDOMBlobImpl>)[implSym]?._buffer || null
      : null;
    const uint8 = buf ? new Uint8Array(buf) : new Uint8Array(0);
    return new ReadableStream({
      start(controller) {
        if (uint8.length > 0) {
          controller.enqueue(uint8);
        }
        controller.close();
      },
    });
  };
}

// Mock window.matchMedia
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

// Mock ResizeObserver
global.ResizeObserver = class ResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Mock HTMLCanvasElement for ECharts in jsdom
const createMockContext2D = () => ({
  canvas: {},
  fillRect: vi.fn(),
  clearRect: vi.fn(),
  getImageData: vi.fn(() => ({ data: [] })),
  putImageData: vi.fn(),
  createImageData: vi.fn(() => []),
  setTransform: vi.fn(),
  drawImage: vi.fn(),
  save: vi.fn(),
  fillText: vi.fn(),
  restore: vi.fn(),
  beginPath: vi.fn(),
  moveTo: vi.fn(),
  lineTo: vi.fn(),
  closePath: vi.fn(),
  stroke: vi.fn(),
  translate: vi.fn(),
  scale: vi.fn(),
  rotate: vi.fn(),
  arc: vi.fn(),
  fill: vi.fn(),
  measureText: vi.fn(() => ({ width: 10 })),
  transform: vi.fn(),
  rect: vi.fn(),
  clip: vi.fn(),
  setLineDash: vi.fn(),
  getLineDash: vi.fn(() => []),
  strokeText: vi.fn(),
  createLinearGradient: vi.fn(() => ({ addColorStop: vi.fn() })),
  createPattern: vi.fn(),
  createRadialGradient: vi.fn(() => ({ addColorStop: vi.fn() })),
});

HTMLCanvasElement.prototype.getContext = vi.fn().mockImplementation((contextId) => {
  if (contextId === '2d') {
    return createMockContext2D();
  }
  return null;
}) as unknown as typeof HTMLCanvasElement.prototype.getContext;
