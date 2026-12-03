import fs from 'node:fs'
import http from 'node:http'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const distDir = path.resolve(__dirname, 'dist')
const indexPath = path.join(distDir, 'index.html')
const port = Number(process.env.PORT || 8080)

const mimeTypes = {
  '.css': 'text/css; charset=utf-8',
  '.html': 'text/html; charset=utf-8',
  '.ico': 'image/x-icon',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.txt': 'text/plain; charset=utf-8',
  '.woff2': 'font/woff2',
}

function sendFile(res, filePath, cacheControl) {
  const ext = path.extname(filePath).toLowerCase()
  res.writeHead(200, {
    'Content-Type': mimeTypes[ext] || 'application/octet-stream',
    'Cache-Control': cacheControl,
  })
  fs.createReadStream(filePath).pipe(res)
}

const server = http.createServer((req, res) => {
  const urlPath = (req.url || '/').split('?')[0]
  if (urlPath === '/health') {
    res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8' })
    res.end(JSON.stringify({ status: 'healthy' }))
    return
  }

  let decodedPath = '/'
  try {
    decodedPath = decodeURIComponent(urlPath)
  } catch {
    res.writeHead(400)
    res.end('Bad Request')
    return
  }

  const relativePath = decodedPath.replace(/^\/+/, '')
  const candidate = path.resolve(distDir, relativePath)
  if (candidate.startsWith(distDir + path.sep) && fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
    const cache = relativePath.startsWith('assets/') ? 'public, max-age=31536000, immutable' : 'no-cache'
    sendFile(res, candidate, cache)
    return
  }

  if (path.extname(relativePath)) {
    res.writeHead(404)
    res.end('Not Found')
    return
  }

  sendFile(res, indexPath, 'no-cache')
})

server.listen(port, '0.0.0.0', () => {
  console.log(`Frontend static server listening on port ${port}`)
})
