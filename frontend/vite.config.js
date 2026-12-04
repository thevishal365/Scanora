import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

function netlifyHeaders(apiOrigin) {
  const policy = [
    "default-src 'none'", "script-src 'self'", "style-src 'self' 'unsafe-inline'",
    "img-src 'self' blob: data:", "font-src 'self'", `connect-src 'self' ${apiOrigin}`,
    "worker-src 'self' blob:", "frame-ancestors 'none'", "base-uri 'none'", "form-action 'none'",
  ].join('; ')
  return {
    name: 'scanora-netlify-headers',
    generateBundle() {
      this.emitFile({
        type: 'asset',
        fileName: '_headers',
        source: [
          '/*',
          `  Content-Security-Policy: ${policy}`,
          '  X-Content-Type-Options: nosniff',
          '  X-Frame-Options: DENY',
          '  Referrer-Policy: no-referrer',
          '  Permissions-Policy: camera=(), microphone=(), geolocation=()',
          '',
        ].join('\n'),
      })
    },
  }
}

export default defineConfig(({ command, mode }) => {
  const endpoint = loadEnv(mode, process.cwd(), 'VITE_').VITE_API_BASE_URL
  const productionBuild = command === 'build' && mode === 'production'
  const netlifyBuild = productionBuild && process.env.NETLIFY === 'true'
  if (netlifyBuild && !endpoint) {
    throw new Error('Set VITE_API_BASE_URL to the HTTPS Render API origin for Netlify builds.')
  }
  const plugins = [react(), tailwindcss()]
  if (productionBuild && endpoint) {
    let origin
    try {
      origin = new URL(endpoint)
    } catch {
      throw new Error('VITE_API_BASE_URL must be an HTTPS origin.')
    }
    if (origin.protocol !== 'https:' || ![origin.origin, `${origin.origin}/`].includes(endpoint)) {
      throw new Error('VITE_API_BASE_URL must be an HTTPS origin.')
    }
    if (netlifyBuild) plugins.push(netlifyHeaders(origin.origin))
  }
  return {
    plugins,
    server: {
      proxy: {
        '/api': 'http://127.0.0.1:8000',
      },
    },
    test: {
      environment: 'jsdom',
      include: ['src/**/*.test.js', 'src/**/*.test.jsx'],
      setupFiles: ['./src/testSetup.js'],
    },
  }
})
