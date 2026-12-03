// Serves dist-preview/ and the real Python backend on one origin, fixed port 5288.
// The backend runs on an internal port and is reached through this server's /api and /health paths.
import { createServer, request as httpRequest } from 'node:http'
import { createServer as createProbe } from 'node:net'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { extname, join, normalize, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const PORT = 5288
const BACKEND_PORT = 5289
const here = fileURLToPath(new URL('.', import.meta.url))
const dist = resolve(here, '..', 'dist-preview')
const server = resolve(here, '..', '..', 'backend', 'server.py')
const fonts = resolve(here, '..', '..', '..', 'ghostwater', 'web', 'public', 'fonts')
const TYPES = { '.woff2': 'font/woff2', '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.svg': 'image/svg+xml' }

const free = (port) => new Promise((ok) => {
  const probe = createProbe()
  probe.once('error', () => ok(false))
  probe.once('listening', () => probe.close(() => ok(true)))
  probe.listen(port, '127.0.0.1')
})

for (const port of [PORT, BACKEND_PORT]) {
  if (!(await free(port))) {
    console.error(`Port ${port} is already in use; stop that process or free the port before running the preview.`)
    process.exit(1)
  }
}
if (!existsSync(dist)) {
  console.error('dist-preview/ is missing; run `npm run preview:standalone`, which builds it first.')
  process.exit(1)
}

const backend = spawn(process.env.PYTHON ?? 'python3', [server], {
  env: { ...process.env, PORT: String(BACKEND_PORT) },
  stdio: ['ignore', 'inherit', 'inherit'],
})
backend.on('exit', (code) => { console.error(`Backend exited (${code}).`); process.exit(code ?? 1) })
const stop = () => { backend.kill(); process.exit(0) }
process.on('SIGINT', stop)
process.on('SIGTERM', stop)

createServer(async (req, res) => {
  const url = (req.url ?? '/').split('?')[0]
  if (url.startsWith('/api/') || url === '/health') {
    const up = httpRequest({ host: '127.0.0.1', port: BACKEND_PORT, path: req.url, method: req.method, headers: req.headers },
      (r) => { res.writeHead(r.statusCode ?? 502, r.headers); r.pipe(res) })
    up.on('error', () => { res.writeHead(502); res.end('backend not ready') })
    req.pipe(up)
    return
  }
  if (url.startsWith('/fonts/') && url.endsWith('.woff2')) {
    try {
      const f = join(fonts, normalize(url.slice(7)).replace(/^(\.\.[/\\])+/, ''))
      if (!f.startsWith(fonts)) throw new Error('outside')
      res.writeHead(200, { 'Content-Type': 'font/woff2' }); res.end(await readFile(f))
    } catch { res.writeHead(404); res.end('not found') }
    return
  }
  const rel = normalize(url === '/' ? '/index.html' : url).replace(/^(\.\.[/\\])+/, '')
  const file = join(dist, rel)
  if (!file.startsWith(dist)) { res.writeHead(403); res.end(); return }
  try {
    const body = await readFile(file)
    res.writeHead(200, { 'Content-Type': TYPES[extname(file)] ?? 'application/octet-stream' })
    res.end(body)
  } catch {
    res.writeHead(404); res.end('not found')
  }
}).listen(PORT, '127.0.0.1', () => console.log(`Night Watch preview: http://127.0.0.1:${PORT}/`))
