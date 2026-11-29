/**
 * Screenshots the link-preview cards (src/pages/og/[card].astro) to dist/og/<card>.jpg, then deletes the card pages
 * from dist/ so only the images are deployed. Run after `astro build` (pnpm build:all does it), like build-cv-pdf.ts.
 * Node 24 runs this .ts file directly (type stripping), so only erasable TypeScript syntax is allowed here.
 *
 * Exits non-zero if the server, browser or screenshot fails, so CI never deploys a page whose og:image is missing.
 */
import { preview } from 'astro';
import { chromium } from '@playwright/test';
import { readdir, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const dist = new URL('../dist/og/', import.meta.url);
// The cards are whatever src/pages/og/[card].astro built (dist/og/<card>/), so a new card can't be left without its image.
const CARDS = (await readdir(dist, { withFileTypes: true })).filter((d) => d.isDirectory()).map((d) => d.name);
if (CARDS.length === 0) throw new Error('no card pages in dist/og/: run `astro build` first');
// The size link previews use (1.91:1): LinkedIn, Slack, X and WhatsApp all crop or scale from it.
const SIZE = { width: 1200, height: 630 };

// Port 4330: next to build-cv-pdf.ts (4329), clear of `astro dev` (4321).
const server = await preview({ root, server: { port: 4330 }, logLevel: 'warn' });
let browser: Awaited<ReturnType<typeof chromium.launch>> | undefined;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: SIZE });
  // A missing map image or font would still screenshot (an empty card), so any failed request fails the build.
  const failed: string[] = [];
  page.on('response', (r) => {
    if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`);
  });
  page.on('requestfailed', (r) => failed.push(`failed ${r.url()}`));
  for (const card of CARDS) {
    const response = await page.goto(`http://localhost:${server.port}/og/${card}/`, { waitUntil: 'networkidle' });
    if (!response?.ok()) throw new Error(`/og/${card}/ returned HTTP ${response?.status()}`);
    // Web fonts must be ready, or the card falls back to system fonts.
    await page.evaluate(() => document.fonts.ready);
    if (failed.length) throw new Error(`/og/${card}/ could not load: ${failed.join(', ')}`);
    const path = fileURLToPath(new URL(`${card}.jpg`, dist));
    await page.screenshot({ path, type: 'jpeg', quality: 85 });
    console.log(`og card written: ${path}`);
    // The card page was only the source of the image: not part of the site.
    await rm(fileURLToPath(new URL(`${card}/`, dist)), { recursive: true, force: true });
  }
} finally {
  await browser?.close();
  await server.stop();
}
