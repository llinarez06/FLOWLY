/* Verificación visual de la skill diseno-producto-bitconsulting.
 * Corre dentro de un contenedor Playwright en la red de docker compose.
 * - Proxy local 5173 -> frontend y 8000 -> backend (mismo origen para CORS).
 * - Bloquea cualquier petición externa.
 * - Captura login, panel, taxonomía, casos, documentos, roles, detalle y carga.
 *
 * Requiere un usuario QA con `must_change_password=false` (super_admin para
 * recorrer todas las pantallas), configurable con QA_EMAIL / QA_PASSWORD.
 * No usa el admin demo para no forzar el cambio de contraseña.
 */
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('playwright');

const OUT = process.env.OUT_DIR || '/work/visual-check';
const APP = process.env.APP_URL || 'http://localhost:5173';
fs.mkdirSync(OUT, { recursive: true });

function proxy(listenPort, targetHost, targetPort) {
  return new Promise((resolve, reject) => {
    const server = http.createServer((req, res) => {
      const target = http.request(
        {
          hostname: targetHost,
          port: targetPort,
          path: req.url,
          method: req.method,
          headers: req.headers,
        },
        (upstream) => {
          res.writeHead(upstream.statusCode || 502, upstream.headers);
          upstream.pipe(res);
        },
      );
      target.on('error', (err) => {
        res.writeHead(502, { 'content-type': 'text/plain' });
        res.end(`proxy error: ${err.message}`);
      });
      req.pipe(target);
    });
    server.on('error', reject);
    server.listen(listenPort, '127.0.0.1', () => resolve(server));
  });
}

(async () => {
  await proxy(5173, process.env.FRONTEND_HOST || 'frontend', 5173);
  await proxy(8000, process.env.BACKEND_HOST || 'backend', 8000);

  const browser = await chromium.launch({ args: ['--no-sandbox'] });
  const errors = [];
  const external = [];
  const summary = [];

  for (const vp of [
    { name: '1600', width: 1600, height: 1000 },
    { name: '1366', width: 1366, height: 768 },
  ]) {
    const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
    const page = await context.newPage();
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(`[${vp.name}] console: ${msg.text()}`);
    });
    page.on('pageerror', (err) => errors.push(`[${vp.name}] pageerror: ${err.message}`));
    page.on('requestfailed', (req) => {
      const failure = req.failure()?.errorText ?? '';
      // Navegación entre pantallas: el navegador cancela fetches en vuelo.
      if (failure.includes('ERR_ABORTED')) return;
      errors.push(`[${vp.name}] requestfailed: ${req.url()} ${failure}`);
    });
    page.on('response', (res) => {
      if (res.status() >= 400) errors.push(`[${vp.name}] http ${res.status()}: ${res.url()}`);
    });

    await page.route('**/*', (route) => {
      const url = new URL(route.request().url());
      if (!['localhost', '127.0.0.1'].includes(url.hostname)) {
        external.push(url.href);
        return route.abort();
      }
      return route.continue();
    });

    await page.goto(`${APP}/login`, { waitUntil: 'load' });
    await page.screenshot({ path: path.join(OUT, `${vp.name}-01-login.png`), fullPage: true });

    await page.waitForSelector('#password');
    // Deja que bootstrap/StrictMode y las fuentes estabilicen antes de escribir:
    // un re-render tardío puede vaciar el input controlado y el navegador
    // bloquea el submit por `required` sin lanzar la petición.
    await page.waitForTimeout(600);
    await page.fill('#tenant', 'demo');
    await page.fill('#email', process.env.QA_EMAIL || 'qa.visual@demo.bitconsulting.com');
    await page.fill('#password', process.env.QA_PASSWORD || 'VisualCheck!123');
    await page.waitForTimeout(150);
    const passwordValue = await page.inputValue('#password');
    if (!passwordValue) {
      await page.fill('#password', process.env.QA_PASSWORD || 'VisualCheck!123');
    }
    await page.click('button[type="submit"]');
    await page.waitForTimeout(2500);
    const loginState = await page.evaluate(() => ({
      path: window.location.pathname,
      error: document.querySelector('.error')?.textContent ?? null,
      session: window.sessionStorage.getItem('gdd-auth'),
    }));
    if (loginState.path !== '/') {
      console.error('Login no navegó:', JSON.stringify(loginState, null, 2));
      console.error('Errores de red:', JSON.stringify(errors.slice(-10), null, 2));
      throw new Error('Login falló en la verificación visual');
    }
    await page.waitForSelector('h2');

    const pages = [
      ['02-panel', '/', 'Panel de control'],
      ['03-diccionarios', '/dictionaries', 'Diccionarios documentales'],
      ['03-taxonomia', '/taxonomy', 'Definiciones de caso'],
      ['04-casos', '/cases', 'Casos y expedientes'],
      ['05-documentos', '/documents', 'Documentos'],
      ['06-roles', '/rbac/roles', 'Roles y permisología'],
      ['08-rrhh', '/hr', 'Recursos humanos'],
    ];

    for (const [key, route, expected] of pages) {
      console.log(`[${vp.name}] visiting ${key} (${route})`);
      try {
        await page.goto(`${APP}${route}`, { waitUntil: 'load' });
        await page.waitForSelector('h2');
      } catch (err) {
        console.error(`[${vp.name}] FALLÓ ${key} url=${page.url()}`);
        console.error(JSON.stringify(errors, null, 2));
        await page.screenshot({
          path: path.join(OUT, `FAILED-${vp.name}-${key}.png`),
          fullPage: true,
        });
        throw err;
      }
      await page.waitForTimeout(400);
      const metrics = await page.evaluate(() => ({
        heading: document.querySelector('h2')?.textContent ?? '',
        docWidth: document.documentElement.scrollWidth,
        viewportWidth: window.innerWidth,
        kpis: document.querySelectorAll('.kpi').length,
        pills: document.querySelectorAll('.pill').length,
        clipped: [...document.querySelectorAll('.pill, .figure, .amount, .lbl, .chip')].filter(
          (el) => el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1,
        ).length,
      }));
      summary.push({ viewport: vp.name, page: key, expected, ...metrics });

      if (key === '02-panel') {
        const fonts = await page.evaluate(async () => {
          await document.fonts.ready;
          const numEl = document.querySelector('td.num, .amount .num');
          return {
            ui: document.fonts.check('600 16px "Plus Jakarta Sans"'),
            num: document.fonts.check('500 13px "JetBrains Mono"'),
            uiComputed: getComputedStyle(document.body).fontFamily,
            numComputed: numEl ? getComputedStyle(numEl).fontFamily : null,
            status: document.fonts.status,
            externalSheets: [...document.styleSheets]
              .map((s) => s.href)
              .filter((href) => href && !href.startsWith(window.location.origin)),
          };
        });
        summary.push({ viewport: vp.name, page: 'fonts', ...fonts });
      }

      await page.screenshot({ path: path.join(OUT, `${vp.name}-${key}.png`), fullPage: true });
    }

    // Menú colapsado (rail moderno).
    await page.goto(`${APP}/`, { waitUntil: 'load' });
    await page.waitForSelector('h2');
    await page.waitForTimeout(300);
    const toggle = page.locator('.sidebar-toggle');
    if (await toggle.count()) {
      await toggle.click();
      await page.waitForTimeout(450);
      const collapsedMetrics = await page.evaluate(() => {
        const layout = document.querySelector('.layout');
        const label = document.querySelector('.sidebar nav a .lbl');
        const sidebar = document.querySelector('.sidebar');
        return {
          collapsed: layout?.classList.contains('collapsed') ?? false,
          sidebarWidth: sidebar ? Math.round(sidebar.getBoundingClientRect().width) : 0,
          labelOpacity: label ? getComputedStyle(label).opacity : null,
          docWidth: document.documentElement.scrollWidth,
          viewportWidth: window.innerWidth,
        };
      });
      summary.push({
        viewport: vp.name,
        page: '11-menu-colapsado',
        expected: 'Rail de iconos',
        ...collapsedMetrics,
        clipped: 0,
      });
      await page.screenshot({
        path: path.join(OUT, `${vp.name}-11-menu-colapsado.png`),
        fullPage: true,
      });
      await toggle.click();
      await page.waitForTimeout(350);
    }

    // Editor de diccionario documental.
    await page.goto(`${APP}/dictionaries`, { waitUntil: 'load' });
    await page.waitForSelector('.definition-list');
    const firstDictionary = page.locator('.definition-list button').first();
    if (await firstDictionary.count()) {
      await firstDictionary.click();
      await page.waitForSelector('#dict-nombre');
      await page.waitForTimeout(300);
      summary.push({
        viewport: vp.name,
        page: '07-diccionarios-editor',
        expected: 'Editor de diccionario',
        docWidth: await page.evaluate(() => document.documentElement.scrollWidth),
        viewportWidth: vp.width,
        clipped: 0,
      });
      await page.screenshot({
        path: path.join(OUT, `${vp.name}-07-diccionarios-editor.png`),
        fullPage: true,
      });
    }

    // Editor de taxonomía con la definición rica (7 tipos de campo).
    await page.goto(`${APP}/taxonomy`, { waitUntil: 'load' });
    await page.waitForSelector('.definition-list');
    const richDefinition = page.locator('.definition-list button', { hasText: 'Proveedor' });
    if (await richDefinition.count()) {
      await richDefinition.first().click();
      await page.waitForSelector('.field-builder');
      await page.waitForTimeout(400);
      summary.push({
        viewport: vp.name,
        page: '07-taxonomia-editor',
        expected: 'Editor con campos',
        docWidth: await page.evaluate(() => document.documentElement.scrollWidth),
        viewportWidth: vp.width,
        clipped: 0,
      });
      await page.screenshot({
        path: path.join(OUT, `${vp.name}-07-taxonomia-editor.png`),
        fullPage: true,
      });
    }

    // Detalle de caso con documentos y panel de carga.
    await page.goto(`${APP}/cases`, { waitUntil: 'load' });
    try {
      await page.waitForSelector('table.data', { timeout: 15000 });
    } catch (err) {
      console.error('No apareció la tabla de casos. url=', page.url());
      console.error('errores=', JSON.stringify(errors, null, 2));
      console.error('texto=', (await page.locator('body').innerText()).slice(0, 500));
      await page.screenshot({
        path: path.join(OUT, `FAILED-${vp.name}-casos.png`),
        fullPage: true,
      });
      throw err;
    }
    const caseRow = page.locator('tr', { hasText: 'PROV-001' });
    await caseRow
      .first()
      .waitFor({ state: 'visible', timeout: 15000 })
      .catch(() => undefined);
    if (await caseRow.count()) {
      await caseRow.first().locator('a').click();
      await page.waitForSelector('h2');
      await page.waitForTimeout(400);
      await page.screenshot({
        path: path.join(OUT, `${vp.name}-08-caso-detalle.png`),
        fullPage: true,
      });
      const uploadButton = page.getByRole('button', { name: /Cargar documento/i }).first();
      if (await uploadButton.count()) {
        await uploadButton.click();
        await page.waitForSelector('.upload-panel');
        await page.waitForTimeout(300);
        await page.screenshot({
          path: path.join(OUT, `${vp.name}-09-caso-carga.png`),
          fullPage: true,
        });

        if (vp.name === '1600') {
          try {
            await page.setInputFiles('.upload-panel input[type="file"]', {
              name: 'contrato-demo.txt',
              mimeType: 'text/plain',
              buffer: Buffer.from('Contrato de demostración cargado desde la UI.'),
            });
            const uploadPanel = page.locator('.upload-panel');
            await uploadPanel
              .locator('.meta-field', { hasText: 'Tipo de documento' })
              .locator('select')
              .selectOption('Contrato');
            const vigencia = uploadPanel.locator('.meta-field', { hasText: 'Vigencia' }).locator('input');
            if (await vigencia.count()) {
              await vigencia.fill('2027-12-31');
            }
            const observaciones = uploadPanel
              .locator('.meta-field', { hasText: 'Observaciones' })
              .locator('input');
            if (await observaciones.count()) {
              await observaciones.fill('Cargado desde la verificación visual');
            }
            const visibleName = page.locator(
              '.upload-panel input[placeholder*="Contrato firmado"]',
            );
            if (await visibleName.count()) await visibleName.fill('Contrato demo UI');
            await page.getByRole('button', { name: /Guardar documento/i }).click();
            await page.waitForSelector('.doc-row', { timeout: 20000 });
            await page.waitForTimeout(400);
            await page.screenshot({
              path: path.join(OUT, '1600-10-caso-documento.png'),
              fullPage: true,
            });
          } catch (uploadError) {
            console.error('Carga UI falló:', uploadError);
            errors.push(`[${vp.name}] upload UI: ${uploadError}`);
          }
        }
      }
    }

    await context.close();
  }

  await browser.close();
  const report = { app: APP, summary, errors, external };
  fs.writeFileSync(path.join(OUT, 'summary.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  process.exit(0);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});