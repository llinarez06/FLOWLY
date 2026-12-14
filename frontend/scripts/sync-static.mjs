import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const distDir = path.resolve(__dirname, '../dist');
const backendMain = path.resolve(__dirname, '../../backend/app/main.py');
const targetDir = path.resolve(__dirname, '../../backend/static_frontend');

// Skip silently in isolated Docker frontend build stages where ../backend does not exist.
if (!fs.existsSync(backendMain)) {
  process.exit(0);
}

if (!fs.existsSync(path.join(distDir, 'index.html'))) {
  console.error('[sync-static] Missing dist/index.html; run vite build first.');
  process.exit(1);
}

fs.rmSync(targetDir, { recursive: true, force: true });
fs.cpSync(distDir, targetDir, { recursive: true });

const assetsDir = path.join(targetDir, 'assets');
const assetCount = fs.existsSync(assetsDir) ? fs.readdirSync(assetsDir).length : 0;
console.log(`[sync-static] Synced dist -> ../backend/static_frontend (${assetCount} asset files)`);
