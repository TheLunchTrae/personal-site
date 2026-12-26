// Screenshots a page of the site, or a 3D scene that no page mounts, and
// reports what the browser logged as errors. Run it with `mise run screenshot`;
// docs/3d.md lists its options.
//
// A page comes from a fresh static export. A scene comes from its stage.ts in
// art/, bundled and served from here, so the site has no route or code for it.
import { spawnSync } from 'node:child_process';
import { mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import path from 'node:path';
import { argv, env, exit, stderr, stdout } from 'node:process';
import { fileURLToPath, URL } from 'node:url';
import { parseArgs } from 'node:util';

import { build } from 'bun';
import { chromium } from 'playwright-core';
import sharp from 'sharp';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const TYPES = {
  '.css': 'text/css',
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.pdf': 'application/pdf',
  '.svg': 'image/svg+xml',
  '.txt': 'text/plain',
  '.webp': 'image/webp',
  '.woff2': 'font/woff2',
};

function fail(message) {
  stderr.write(`screenshot: ${message}\n`);
  exit(1);
}

function parseViewport(text) {
  const match = /^(\d+)x(\d+)(?:@(\d+(?:\.\d+)?))?$/u.exec(text);
  if (match === null) {
    return fail(`"${text}" isn't a viewport such as 1440x900, or 390x844@3 for three device pixels per CSS pixel.`);
  }
  const [, width, height, scale = '1'] = match;
  return { name: text, size: { width: Number(width), height: Number(height) }, scale: Number(scale) };
}

/** A camera named in scene.json, or one spelled x,y,z:x,y,z with an optional :fov. */
function parseCamera(text, cameras) {
  if (Object.hasOwn(cameras, text)) {
    return { name: text, ...cameras[text] };
  }
  const [at = [], look = [], [fov = 50] = []] = text.split(':').map((part) => part.split(',').map(Number));
  if (at.length !== 3 || look.length !== 3 || ![...at, ...look, fov].every((part) => Number.isFinite(part))) {
    return fail(
      `"${text}" isn't x,y,z:x,y,z (where the camera is, then where it looks) or one of: ${Object.keys(cameras).join(', ')}.`,
    );
  }
  return { name: text.replaceAll(/[:,]/gu, '_'), at, look, fov };
}

function parseScroll(text) {
  const match = /^(\d+)(%?)$/u.exec(text);
  if (match === null) {
    return fail(`"${text}" isn't a scroll position such as 600, in CSS pixels, or 50%, of the way down.`);
  }
  const [, amount, percent] = match;
  const top = percent === '' ? amount : `(document.documentElement.scrollHeight - innerHeight) * ${amount} / 100`;
  return { name: `scroll-${text.replace('%', 'pc')}`, top };
}

const list = (values) => values.flatMap((value) => value.split(/\s+/u)).filter((value) => value !== '');

/** Serves files from the first folder that has them, and `pages` from memory. */
async function serve(folders, pages) {
  const find = async (pathname) => {
    for (const folder of folders) {
      const file = path.join(folder, pathname.endsWith('/') ? `${pathname}index.html` : pathname);
      const found = await stat(file).catch(() => null);
      if (found?.isFile()) {
        return file;
      }
    }
    return null;
  };
  const server = createServer((request, response) => {
    const { pathname } = new URL(request.url ?? '/', 'http://localhost');
    const page = pages[pathname];
    if (page !== undefined) {
      response.setHeader('content-type', page.type).end(page.body);
      return;
    }
    void find(decodeURIComponent(pathname)).then(async (file) => {
      if (file === null) {
        // Browsers ask for this unprompted, and the site has none to serve.
        response.writeHead(pathname === '/favicon.ico' ? 204 : 404).end();
        return;
      }
      const type = TYPES[path.extname(file)] ?? 'application/octet-stream';
      response.setHeader('content-type', type).end(await readFile(file));
    });
  });
  await new Promise((resolve) => {
    server.listen(0, '127.0.0.1', resolve);
  });
  return { url: `http://127.0.0.1:${server.address().port}`, close: () => server.close() };
}

function openRoute() {
  if (spawnSync('bun', ['run', 'build'], { cwd: ROOT, stdio: ['ignore', 'ignore', 'inherit'] }).status !== 0) {
    return fail('the site failed to build.');
  }
  return serve([`${ROOT}/out`], {});
}

async function openScene(scene, options) {
  const bundle = await build({
    entrypoints: [`${ROOT}/art/${scene}/stage.ts`],
    target: 'browser',
    sourcemap: 'inline',
  });
  const html = `<!doctype html>
    <title>${scene}</title>
    <style>
      html, body, main { height: 100%; margin: 0; overflow: hidden; background: #000; }
      canvas { display: block; width: 100%; height: 100%; }
    </style>
    <main></main>
    <script type="module">
      import { mount } from '/stage.js';
      window.stage = await mount(document.querySelector("main"), ${JSON.stringify(options)});
    </script>`;
  return serve([`${ROOT}/public`], {
    '/': { type: TYPES['.html'], body: html },
    '/stage.js': { type: TYPES['.js'], body: await bundle.outputs[0].text() },
  });
}

/** Resolves after the browser has drawn a few frames, so the last change is on screen. */
const DRAWN =
  'new Promise((done) => { let left = 3; (function next() { left-- ? requestAnimationFrame(next) : done(); })(); })';

/** Opens one page and takes its shots; `problems` collects what goes wrong in it. */
async function capture(browser, url, { viewport, shots, ready }, problems) {
  const page = await browser.newPage({ viewport: viewport.size, deviceScaleFactor: viewport.scale });
  const failed = new Promise((_resolve, reject) => {
    page.on('pageerror', (error) => {
      problems.push(`${viewport.name}: ${error.message}`);
      reject(error);
    });
  });
  failed.catch(() => undefined);
  page.on('console', (message) => {
    if (message.type() === 'error') {
      problems.push(`${viewport.name}: ${message.text()} (${message.location().url})`);
    }
  });
  page.on('requestfailed', (request) => {
    problems.push(`${viewport.name}: ${request.url()} ${request.failure()?.errorText ?? 'failed'}`);
  });
  await page.goto(url);
  await Promise.race([page.waitForFunction(ready, null, { timeout: 90_000 }), failed]);
  for (const { pose, save } of shots) {
    await page.evaluate(`{ ${pose}; } ${DRAWN}`);
    await save(await page.screenshot());
  }
  await page.close();
}

const { values, positionals } = parseArgs({
  args: argv.slice(2),
  allowPositionals: true,
  options: {
    viewport: { type: 'string', multiple: true, default: ['1440x900'] },
    scroll: { type: 'string', multiple: true, default: ['0'] },
    camera: { type: 'string', multiple: true, default: [] },
    preset: { type: 'string', default: 'high' },
    time: { type: 'string', default: '2' },
    stills: { type: 'boolean', default: false },
  },
});
const [target] = positionals;
if (target === undefined) {
  fail('name a page, such as /about/, or a scene in art/.');
}
if (!env['CHROME_PATH']) {
  fail('set CHROME_PATH to a Chrome or Chromium executable.');
}

const isRoute = target.startsWith('/');
const subject = isRoute ? target.split('/').filter(Boolean).join('-') || 'home' : target;
const folder = path.join(ROOT, 'artifacts/screenshots', subject);
const savePng = (viewport, name) => async (png) => {
  const file = path.join(folder, `${name}-${viewport.name}.png`);
  await mkdir(folder, { recursive: true });
  await writeFile(file, png);
  stdout.write(`${path.relative(ROOT, file)}\n`);
};
const viewports = list(values.viewport).map((text) => parseViewport(text));

const pose = ({ at, look, fov }) => `stage.show(${JSON.stringify({ at, look, fov })})`;

/** One browser page per viewport, each with its shots. */
async function plan() {
  if (isRoute) {
    const positions = list(values.scroll).map((text) => parseScroll(text));
    return viewports.map((viewport) => ({
      viewport,
      ready: 'document.fonts.status === "loaded"',
      shots: positions.map(({ name, top }) => ({
        pose: `scrollTo({ top: ${top}, behavior: "instant" })`,
        save: savePng(viewport, name),
      })),
    }));
  }
  const file = `${ROOT}/art/${target}/scene.json`;
  const text = await readFile(file, 'utf8').catch(() => fail(`there is no ${path.relative(ROOT, file)}.`));
  const { cameras, stills } = JSON.parse(text);
  const ready = 'window.stage !== undefined';
  if (values.stills) {
    // Stills of one size share a page, so the scene loads once for all of them.
    const sizes = Map.groupBy(Object.entries(stills), ([, { viewport }]) => viewport);
    return [...sizes].map(([viewport, entries]) => ({
      viewport: parseViewport(viewport),
      ready,
      shots: entries.map(([to, { camera }]) => ({
        pose: pose(parseCamera(camera, cameras)),
        save: async (png) => {
          await sharp(png).webp({ quality: 80 }).toFile(path.join(ROOT, to));
          stdout.write(`${to}\n`);
        },
      })),
    }));
  }
  const named = values.camera.length > 0 ? list(values.camera) : Object.keys(cameras);
  const shots = named.map((camera) => parseCamera(camera, cameras));
  return viewports.map((viewport) => ({
    viewport,
    ready,
    shots: shots.map((shot) => ({ pose: pose(shot), save: savePng(viewport, shot.name) })),
  }));
}

const pages = await plan();
const site = isRoute
  ? await openRoute()
  : await openScene(target, { preset: values.preset, time: Number(values.time) });
const browser = await chromium.launch({ executablePath: env['CHROME_PATH'] });
const problems = [];
try {
  for (const page of pages) {
    await capture(browser, new URL(isRoute ? target : '/', site.url).href, page, problems);
  }
} catch (error) {
  problems.push(error.message);
} finally {
  await browser.close();
  site.close();
}
if (problems.length > 0) {
  fail(`the browser reported errors:\n${[...new Set(problems)].join('\n')}`);
}
