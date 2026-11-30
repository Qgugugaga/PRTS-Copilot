import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: { outDir: '../../build/i2/frontend', emptyOutDir: true },
  server: { host: '127.0.0.1', cors: false, strictPort: true },
  preview: { host: '127.0.0.1', cors: false, strictPort: true },
});
