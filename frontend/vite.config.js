import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'build',
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/setupTests.js',
    testTimeout: 15000,
    exclude: ['**/node_modules/**', '**/dist/**', '**/build/**', 'e2e/**'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html'],
      include: ['src/**/*.js'],
      exclude: [
        'src/**/Styled*.js',
        'src/globalStyles.js',
        'src/index.js',
        'src/reportWebVitals.js',
        'src/setupTests.js',
        'src/tests/**',
        'src/test-utils/**',
      ],
      thresholds: {
        lines: 80,
        statements: 80,
      },
    },
  },
  esbuild: {
    loader: 'jsx',
    include: /src\/.*\.jsx?$/,
    exclude: [],
  },
  optimizeDeps: {
    esbuildOptions: {
      loader: {
        '.js': 'jsx',
      },
    },
  },
  server: {
    port: 3000,
    open: false,
  },
  define: {
    'process.env': {},
  },
});
