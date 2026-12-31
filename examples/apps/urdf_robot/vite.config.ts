import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
    plugins: [vue()],
    server: {
        port: 5173,
        strictPort: true,
    },
    build: {
        target: 'esnext',
        minify: false,
        sourcemap: false,
    },
    clearScreen: false,
})
