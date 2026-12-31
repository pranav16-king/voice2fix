import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const DEFAULT_BACKEND_ORIGIN = 'https://voice2fix-backend-production-f6647ba9.up.railway.app';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '');
  const configuredApiBase = (env.API_BASE_URL || env.VITE_API_BASE_URL || '')
    .trim()
    .replace(/\/+$/, '');
  const derivedOrigin = /^https?:\/\//i.test(configuredApiBase)
    ? configuredApiBase.replace(/\/api$/i, '')
    : '';
  const proxyTarget = env.VITE_PROXY_TARGET || derivedOrigin || DEFAULT_BACKEND_ORIGIN;
  const devHost = env.VITE_DEV_HOST || '127.0.0.1';
  const devPort = Number(env.VITE_DEV_PORT) || 5173;

  return {
    plugins: [tailwindcss(), react()],
    resolve: {
      alias: {
        'react-native': 'react-native-web',
      },
      extensions: ['.web.tsx', '.web.ts', '.tsx', '.ts', '.web.jsx', '.web.js', '.jsx', '.js'],
    },
    define: {
      __DEV__: JSON.stringify(mode !== 'production'),
      'import.meta.env.API_BASE_URL': JSON.stringify(configuredApiBase),
    },
    build: {
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              { name: 'vendor-react', test: /node_modules[\\/](react|react-dom|react-router|react-router-dom)[\\/]/ },
              { name: 'vendor-query', test: /node_modules[\\/]@tanstack[\\/]/ },
              { name: 'vendor-charts', test: /node_modules[\\/](recharts|d3-[^\\/]+|victory-vendor)[\\/]/ },
              { name: 'vendor-maps', test: /node_modules[\\/](leaflet|react-leaflet|maplibre-gl)[\\/]/ },
              { name: 'vendor-icons', test: /node_modules[\\/]lucide-react[\\/]/ },
            ],
          },
        },
      },
    },
    server: {
      host: devHost,
      port: devPort,
      proxy: {
        '/api': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/get-language': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/set-language': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/translate': {
          target: proxyTarget,
          changeOrigin: true,
        },
        '/health': {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
