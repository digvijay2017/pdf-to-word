// Serves the finished website for the tests, as Caddy does for visitors.
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";

const ROOT = new URL("../out", import.meta.url).pathname.replace(/^\/([A-Z]:)/i, "$1");
const TYPES = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".jpg": "image/jpeg",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
  ".pdf": "application/pdf",
  ".svg": "image/svg+xml",
  ".txt": "text/plain",
};

createServer((request, response) => {
  let path = join(ROOT, normalize(decodeURIComponent(new URL(request.url, "http://x").pathname)));
  if (existsSync(path) && statSync(path).isDirectory()) path = join(path, "index.html");
  const found = path.startsWith(normalize(ROOT)) && existsSync(path);
  response.writeHead(found ? 200 : 404, { "content-type": TYPES[extname(path)] ?? "application/octet-stream" });
  if (found) createReadStream(path).pipe(response);
  else response.end();
}).listen(3201, "127.0.0.1");
