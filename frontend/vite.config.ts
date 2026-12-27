import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { parse } from 'yaml'

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))
// Name, headline and limits come from the one config file the backend uses too.
const app = parse(readFileSync(here('../config/app.yaml'), 'utf8'))

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    { name: 'app-title', transformIndexHtml: (html) => html.replaceAll('%APP_NAME%', app.name) },
  ],
  define: { __APP__: JSON.stringify(app) },
  resolve: { alias: { '@': here('./src') } },
  server: { proxy: { '/api': 'http://127.0.0.1:8080', '/examples': 'http://127.0.0.1:8080' } },
})
