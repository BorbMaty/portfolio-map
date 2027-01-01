/**
 * Phase 1 smoke tests against the production build (see playwright.config.ts).
 * Project lists are read from the MDX frontmatter so new projects are covered automatically.
 */
import { test, expect } from '@playwright/test';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { isDraftSource } from '../src/lib/draft.ts';
import { JOURNEY, regions } from '../src/map/regions.ts';
import { cropPosition } from '../src/map/crop.ts';
import { i18n, langPaths, LANGS } from '../src/lib/i18n.ts';

// Minimal frontmatter read: only slug and draft are needed, and both are plain one-line scalars.
const projectDir = new URL('../src/content/projects/', import.meta.url);
const projects = readdirSync(projectDir)
  .filter((f) => f.endsWith('.mdx'))
  .map((f) => {
    const src = readFileSync(new URL(f, projectDir), 'utf8');
    const slug = src.match(/^slug:\s*(\S+)/m)?.[1];
    if (!slug) throw new Error(`${f}: no slug in frontmatter`);
    return { slug, draft: isDraftSource(src), youtube: /^hero:\s*\n\s+kind:\s*youtube\b/m.test(src) };
  });
const published = projects.filter((p) => !p.draft).map((p) => p.slug);
const drafts = projects.filter((p) => p.draft).map((p) => p.slug);
const videoProjects = projects.filter((p) => !p.draft && p.youtube).map((p) => p.slug);

// Every page of the site, in every language.
const pages = LANGS.flatMap((lang) =>
  ['/', '/cv/', '/about/', ...published.map((s) => `/projects/${s}/`)].map(i18n(lang).href),
);
const cvPdfs = LANGS.map((lang) => `/cv${i18n(lang).suffix}.pdf`);

// Same fallback as astro.config.mjs: run the tests with the SITE_URL the build used.
const site = process.env.SITE_URL || 'http://localhost:4321';

test('isDraftSource reads only the frontmatter and every YAML spelling of true', () => {
  expect(isDraftSource('---\ntitle: a\ndraft: true\n---\nbody')).toBe(true);
  expect(isDraftSource('---\r\ndraft: True  # wip\r\n---\r\n')).toBe(true);
  expect(isDraftSource('---\ndraft: false\n---\n')).toBe(false);
  expect(isDraftSource('---\ntitle: a\n---\n```yaml\ndraft: true\n```\n')).toBe(false);
});

test('English has no URL prefix, and an unknown locale falls back to it', () => {
  expect(i18n('en').href('/cv/')).toBe('/cv/');
  expect(i18n(undefined).lang).toBe('en');
  expect(i18n('xx').lang).toBe('en');
  expect(i18n('hu').href('/#contact')).toBe('/hu/#contact');
  expect(i18n('hu').path('/hu/cv/')).toBe('/cv/');
  expect(langPaths().map((p) => p.params.lang)).toEqual(LANGS.map((l) => (l === 'en' ? undefined : l)));
});

for (const lang of LANGS) {
  test(`${lang}: pages declare their language and link within it`, async ({ page }) => {
    const { href, t } = i18n(lang);
    await page.goto(href('/'));
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
    await expect(page.locator('.story')).toHaveText(t.story);
    await page.getByRole('navigation').getByRole('link', { name: t.nav.cv, exact: true }).click();
    await expect(page).toHaveURL(href('/cv/'));
    await expect(page.locator('html')).toHaveAttribute('lang', lang);
  });
}

test('the switcher opens the same page in the other language, and hreflang lists every version', async ({ page }) => {
  for (const path of ['/', '/cv/', `/projects/${published[0]}/`]) {
    await page.goto(path);
    for (const lang of LANGS) {
      const url = new URL(i18n(lang).href(path), site).href;
      await expect(page.locator(`link[rel="alternate"][hreflang="${lang}"]`)).toHaveAttribute('href', url);
    }
    await expect(page.locator('link[hreflang="x-default"]')).toHaveAttribute('href', new URL(path, site).href);
    for (const lang of [...LANGS].reverse()) {
      await page.locator(`.langs a[hreflang="${lang}"]`).click();
      await expect(page).toHaveURL(i18n(lang).href(path));
      await expect(page.locator('.langs a[aria-current]')).toHaveAttribute('hreflang', lang);
    }
  }
  // The 404 page has no other version: its switcher leads home.
  await page.goto('/no-such-page/');
  await expect(page.locator('.langs a[hreflang="hu"]')).toHaveAttribute('href', '/hu/');
  await expect(page.locator('link[hreflang]')).toHaveCount(0);
});

test('no page scrolls sideways on a 320 px screen', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  for (const path of pages) {
    await page.goto(path);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(320);
  }
});

test('the site fonts contain every letter the pages use', async ({ page }) => {
  // The hu-ro font files are small subsets (astro.config.mjs): a letter missing from them would show in another font.
  for (const path of pages) {
    await page.goto(path);
    const text = (await page.locator('body').innerText()) + (await page.title());
    const extended = [...new Set(text.match(/[\u0100-\u024f]/g) ?? [])].join('');
    expect(extended, path).toMatch(/^[ĂăŐőŰűȘșȚț]*$/);
  }
});

test('there is at least one published project', () => {
  expect(published.length).toBeGreaterThan(0);
});

for (const path of [...pages, ...cvPdfs, '/map/preview.webp']) {
  test(`GET ${path} returns 200`, async ({ request }) => {
    const res = await request.get(path);
    expect(res.status()).toBe(200);
  });
}

test('unknown route shows the 404 page', async ({ page }) => {
  // Slash-ending path: with trailingSlash 'always', astro preview answers slash-less URLs with its own bare
  // 404 before reaching 404.html (Cloudflare Pages serves 404.html for any unknown path).
  const res = await page.goto('/no-such-page/');
  expect(res?.status()).toBe(404);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Here be dragons');
  // Not a real page: crawlers must not index it, and it must not claim a canonical URL.
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex');
  await expect(page.locator('link[rel="canonical"], meta[property="og:url"]')).toHaveCount(0);
});

test('internal links resolve directly, without redirects', async ({ page, request }) => {
  // Collect every same-site link from every page, then require a direct 200: a slash-less page link
  // would cost a redirect per click on Cloudflare Pages.
  const links = new Set<string>();
  for (const path of pages) {
    await page.goto(path);
    for (const href of await page.locator('a[href^="/"]').evaluateAll((as) => as.map((a) => a.getAttribute('href')!))) {
      links.add(href.split('#')[0] || '/');
    }
  }
  for (const href of links) {
    const res = await request.get(href, { maxRedirects: 0 });
    expect(res.status(), `link ${href}`).toBe(200);
  }
});

test('the footer links to the privacy note', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('contentinfo').getByRole('link', { name: 'Privacy' }).click();
  await expect(page).toHaveURL(/\/about\/#privacy$/);
  await expect(page.locator('#privacy:target')).toHaveText('Privacy');
});

test('/cv has exactly one h1', async ({ page }) => {
  await page.goto('/cv/');
  await expect(page.locator('h1')).toHaveCount(1);
});

for (const slug of published) {
  test(`project ${slug} has title, pitch, a link and OG tags`, async ({ page }) => {
    await page.goto(`/projects/${slug}/`);
    const title = (await page.locator('h1').innerText()).trim();
    expect(title).not.toBe('');
    await expect(page.locator('.pitch')).not.toBeEmpty();
    expect(await page.locator('.links a[href]').count()).toBeGreaterThanOrEqual(1);
    // Plain string checks (no RegExp built from content, so titles like "C++" can't break them).
    const ogTitle = await page.locator('meta[property="og:title"]').getAttribute('content');
    expect(ogTitle?.startsWith(title)).toBe(true);
    // Exact absolute URLs on the configured site, so a localhost build can never pass for production.
    const expectedUrl = new URL(`/projects/${slug}/`, site).href;
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute('href', expectedUrl);
    await expect(page.locator('meta[property="og:url"]')).toHaveAttribute('content', expectedUrl);
    const ogImage = await page.locator('meta[property="og:image"]').getAttribute('content');
    expect(new URL(ogImage ?? '').origin).toBe(new URL(site).origin);
  });
}

for (const slug of drafts) {
  test(`draft ${slug} is not published or linked`, async ({ page, request }) => {
    for (const lang of LANGS) {
      expect((await request.get(i18n(lang).href(`/projects/${slug}/`))).status()).toBe(404);
    }
    for (const path of pages) {
      await page.goto(path);
      await expect(page.locator(`a[href*="/projects/${slug}"]`)).toHaveCount(0);
    }
  });
}

test('every image has alt text; content images describe themselves', async ({ page }) => {
  for (const path of pages) {
    await page.goto(path);
    // Decorative images (quest-log thumbnails, map backdrop) carry alt="" on purpose; a missing attribute is a bug.
    await expect(page.locator('img:not([alt])'), `${path}: <img> without alt`).toHaveCount(0);
    // Images inside the project panel (hero, body figures, gallery) are content and need a description.
    await expect(page.locator('.panel img[alt=""]'), `${path}: content image with empty alt`).toHaveCount(0);
  }
  // Guard against a vacuous pass: if `.panel` were renamed, the selector above would match nothing.
  await page.goto(`/projects/${published[0]}/`);
  expect(await page.locator('.panel img').count()).toBeGreaterThan(0);
});

test('Download CV saves a real PDF with a name-based ASCII filename', async ({ page }) => {
  for (const [path, name] of LANGS.flatMap((l) => ['/', '/cv/'].map((p) => [i18n(l).href(p), i18n(l).t.downloadCv]))) {
    await page.goto(path);
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      page.getByRole('link', { name }).click(),
    ]);
    // e.g. Matyas-Levente-Borbath-CV.pdf: accents stripped, never the bare "cv.pdf" or an error page saved as .htm.
    expect(download.suggestedFilename(), path).toMatch(/^[A-Za-z0-9]+(-[A-Za-z0-9]+)*-CV\.pdf$/);
    const head = readFileSync(await download.path()).subarray(0, 5).toString('latin1');
    expect(head, `${path}: downloaded file is not a PDF`).toBe('%PDF-');
  }
});

test('quest-log images are never upscaled from a too-small source', async ({ page }) => {
  // For srcset images Chrome reports naturalWidth as the slot width it derived from `sizes`; if that is smaller than
  // the rendered width, the chosen file is stretched (the blurry flagship cards fixed on 2026-11-28).
  for (const width of [800, 1000, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    const imgs = page.locator('.quest img');
    await imgs.last().scrollIntoViewIfNeeded();
    for (const img of await imgs.all()) {
      await expect(img).toHaveJSProperty('complete', true);
      const { shown, slot } = await img.evaluate((i: HTMLImageElement) => ({
        shown: i.getBoundingClientRect().width,
        slot: i.naturalWidth,
      }));
      expect(slot, `viewport ${width}: ${await img.getAttribute('src')}`).toBeGreaterThanOrEqual(Math.floor(shown));
    }
  }
});

test('gallery lightbox opens, browses with wrap-around and closes back to the thumbnail', async ({ page }) => {
  // Uses the first published project that has a gallery of at least two images.
  let thumbs = page.locator('.gallery a');
  for (const slug of published) {
    await page.goto(`/projects/${slug}/`);
    if ((await thumbs.count()) >= 2) break;
  }
  const total = await thumbs.count();
  test.skip(total < 2, 'no published project has a gallery of two or more images');
  const viewer = page.getByRole('dialog', { name: 'Image viewer' });
  const count = viewer.locator('.count');
  const altOf = (i: number) => thumbs.nth(i).locator('img').getAttribute('alt');

  // Click opens the clicked image, with its alt text as the caption.
  await thumbs.first().click();
  await expect(viewer).toBeVisible();
  await expect(count).toHaveText(`1 / ${total}`);
  await expect(viewer.locator('figcaption')).toHaveText((await altOf(0))!);
  await expect(viewer.locator('img')).toHaveAttribute('alt', (await altOf(0))!);

  // Arrows move both ways and wrap at the ends; the arrow keys do the same.
  await viewer.getByRole('button', { name: 'Next image' }).click();
  await expect(count).toHaveText(`2 / ${total}`);
  await viewer.getByRole('button', { name: 'Previous image' }).click();
  await viewer.getByRole('button', { name: 'Previous image' }).click();
  await expect(count).toHaveText(`${total} / ${total}`);
  await page.keyboard.press('ArrowRight');
  await expect(count).toHaveText(`1 / ${total}`);

  // Esc closes and returns focus to the thumbnail; so does the × button.
  await page.keyboard.press('Escape');
  await expect(viewer).toBeHidden();
  await expect(thumbs.first()).toBeFocused();
  await thumbs.nth(1).click();
  await viewer.getByRole('button', { name: 'Close' }).click();
  await expect(viewer).toBeHidden();
  await expect(thumbs.nth(1)).toBeFocused();
});

/** Open the landing page, bring the map into view and wait until OpenSeadragon has drawn the first full view. */
async function openLiveMap(page: import('@playwright/test').Page, path = '/') {
  await page.goto(path);
  await page.locator('#map').scrollIntoViewIfNeeded();
  await expect(page.locator('.map-frame.is-loaded')).toBeVisible({ timeout: 15_000 });
}

test('phones never load the map JS', async ({ page }) => {
  // The map is display:none below 768 px, so client:visible never fires.
  await page.setViewportSize({ width: 390, height: 844 });
  const requests: string[] = [];
  page.on('request', (r) => requests.push(r.url()));
  await page.goto('/');
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.waitForLoadState('networkidle');
  expect(requests.filter((u) => /MapIsland|openseadragon|terrain_files/.test(u))).toEqual([]);
});

test('landmarks stay pinned to the map while zooming', async ({ page }) => {
  // Reduced motion: OpenSeadragon jumps instead of animating, so positions can be read right after a click.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await openLiveMap(page);
  const frame = (await page.locator('.map-frame').boundingBox())!;
  const centre = { x: frame.x + frame.width / 2, y: frame.y + frame.height / 2 };
  const offsets = async () =>
    Promise.all(
      (await page.locator('.map-landmarks li').all()).map(async (li) => {
        const b = (await li.boundingBox())!;
        return { dx: b.x + b.width / 2 - centre.x, dy: b.y + b.height / 2 - centre.y };
      }),
    );
  const spread = (o: { dx: number }[]) => o.reduce((a, p) => a + Math.abs(p.dx), 0);
  const before = await offsets();
  await page.getByRole('button', { name: 'Zoom in' }).click();
  await expect.poll(async () => spread(await offsets())).toBeGreaterThan(spread(before) * 1.3);
  const after = await offsets();
  // Zooming about the centre scales every landmark's offset from the centre by the same factor (1.6), which is
  // what being pinned to the image means. Landmarks pushed out of the frame are clipped, but their position holds.
  for (const [i, b] of before.entries()) {
    if (Math.hypot(b.dx, b.dy) < 20) continue; // too close to the centre for a stable ratio
    expect(after[i].dx).toBeCloseTo(b.dx * 1.6, -1);
    expect(after[i].dy).toBeCloseTo(b.dy * 1.6, -1);
  }
});

test('the map keyboard keys cannot flip the terrain under the labels', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await openLiveMap(page);
  // Measured against the frame: focusing the canvas may scroll the page, which moves everything equally.
  const inFrame = async () => {
    const [li, frame] = await Promise.all([
      page.locator('.map-landmarks li').first().boundingBox(),
      page.locator('.map-frame').boundingBox(),
    ]);
    return { x: Math.round(li!.x - frame!.x), y: Math.round(li!.y - frame!.y) };
  };
  const before = await inFrame();
  await page.locator('.openseadragon-canvas').focus();
  await page.keyboard.press('f');
  await page.keyboard.press('r');
  await page.waitForTimeout(300);
  expect(await inFrame()).toEqual(before);
});

for (const [lang, colorScheme] of LANGS.flatMap((l) => [[l, 'light'], [l, 'dark']] as const)) {
  test(`map budgets (${lang}, ${colorScheme}): first view tiles < 800 KB, everything else < 300 KB`, async ({ page }) => {
    // Collect the size promises and await them all before summing: sizes() resolves after the event fires.
    const pending: Promise<{ url: string; bytes: number }>[] = [];
    page.on('requestfinished', (r) => pending.push(r.sizes().then((s) => ({ url: r.url(), bytes: s.responseBodySize }))));
    await page.emulateMedia({ colorScheme }); // dark = the night theme, with the night render's tiles
    await openLiveMap(page, i18n(lang).href('/'));
    await page.waitForLoadState('networkidle');
    const sizes = await Promise.all(pending);
    const isTile = (u: string) => /\/map(-night)?\/terrain_files\//.test(u);
    const sum = (pick: (u: string) => boolean) => sizes.filter((s) => pick(s.url)).reduce((a, s) => a + s.bytes, 0);
    const tiles = sum(isTile);
    const rest = sum((u) => !isTile(u));
    console.log(`map budget (${lang}, ${colorScheme}): tiles ${Math.round(tiles / 1024)} KB, rest ${Math.round(rest / 1024)} KB`);
    expect(tiles).toBeGreaterThan(0);
    expect(tiles).toBeLessThan(800 * 1024);
    expect(rest).toBeLessThan(300 * 1024);
  });
}

test('each theme loads only its own map tiles, and the toggle switches them', async ({ page }) => {
  // Every request asked for (not only finished ones): the point is that the hidden layer never asks.
  const tiles = { day: 0, night: 0 };
  page.on('request', (r) => {
    if (r.url().includes('/map/terrain_files/')) tiles.day++;
    if (r.url().includes('/map-night/terrain_files/')) tiles.night++;
  });
  await page.emulateMedia({ colorScheme: 'light' });
  await openLiveMap(page);
  await page.waitForLoadState('networkidle');
  expect(tiles.day).toBeGreaterThan(0);
  expect(tiles.night).toBe(0); // the night layer sits at opacity 0: no downloads for day visitors
  await page.getByRole('button', { name: /theme/i }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'night');
  await expect.poll(() => tiles.night, { timeout: 10_000 }).toBeGreaterThan(0);
  await expect(page.locator('.map-frame img.day')).toHaveCSS('display', 'none'); // the night preview shows
  // The day layer is now hidden: zooming in loads new night tiles and no day tiles.
  await page.waitForLoadState('networkidle');
  const dayBefore = tiles.day;
  const nightBefore = tiles.night;
  await page.getByRole('button', { name: 'Zoom in' }).click();
  await page.waitForLoadState('networkidle');
  expect(tiles.night).toBeGreaterThan(nightBefore);
  expect(tiles.day).toBe(dayBefore);
});

test('the night theme opens straight onto the night map', async ({ page }) => {
  let dayTiles = 0;
  page.on('request', (r) => {
    if (r.url().includes('/map/terrain_files/')) dayTiles++;
  });
  await page.emulateMedia({ colorScheme: 'dark' });
  await openLiveMap(page);
  await page.waitForLoadState('networkidle');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'night');
  expect(dayTiles).toBe(0);
});

test('the map shows the terrain at its own aspect ratio', async ({ page }) => {
  await page.goto('/');
  // Landmarks are placed as fractions of the render, so the frame must match its aspect ratio exactly.
  await expect(page.locator('.map-frame')).toHaveAttribute('style', /aspect-ratio:\s*\d+ \/ \d+/);
  await expect(page.locator('.map-frame img.day')).toHaveAttribute('src', '/map/preview.webp');
  await expect(page.locator('.map-frame img.night')).toHaveAttribute('src', '/map-night/preview.webp');
});

test('no draft media is copied into dist/', () => {
  const files = (dir: URL) =>
    readdirSync(dir, { recursive: true, withFileTypes: true })
      .filter((e) => e.isFile())
      .map((e) => join(e.parentPath, e.name));
  const hash = (file: string) => createHash('sha256').update(readFileSync(file)).digest('hex');
  // Byte-identical copies are what leaks: Astro emits an imported original and only deletes it after transforming it.
  const distHashes = new Set(files(new URL('../dist/', import.meta.url)).map(hash));
  for (const slug of drafts) {
    const media = new URL(`../src/assets/media/${slug}/`, import.meta.url);
    if (!existsSync(media)) continue;
    for (const file of files(media)) {
      expect(distHashes.has(hash(file)), `draft media ${file} found in dist/`).toBe(false);
    }
  }
});

test('the production build contains no TODO( placeholders', () => {
  // Scans every text file in dist/. cv.pdf is printed from /cv/, so a clean cv/index.html means a clean PDF
  // (the PDF itself stores text in compressed streams, which a plain search can't read).
  const dist = new URL('../dist/', import.meta.url);
  const offenders = readdirSync(dist, { recursive: true, withFileTypes: true })
    .filter((e) => e.isFile() && /\.(html|xml|txt|json|js|css)$/.test(e.name))
    .map((e) => join(e.parentPath, e.name))
    .filter((file) => readFileSync(file, 'utf8').includes('TODO('));
  expect(offenders, 'files still containing TODO(').toEqual([]);
});

test('YouTube heroes load no iframe until the poster is clicked', async ({ page }) => {
  // Dormant until a project has a video hero (tractor-vr uses an image until its video is uploaded).
  test.skip(videoProjects.length === 0, 'no published project has a YouTube hero yet');
  // Block YouTube itself so the test stays offline and fast; only the iframe insertion matters.
  await page.route(/youtube(-nocookie)?\.com/, (route) => route.abort());
  for (const slug of videoProjects) {
    await page.goto(`/projects/${slug}/`);
    await expect(page.locator('iframe')).toHaveCount(0);
    await expect(page.locator('.video .play')).toHaveAttribute('href', /^https:\/\/www\.youtube\.com\/watch\?v=/);
    await page.locator('.video .play').click();
    await expect(page.locator('iframe[src*="youtube-nocookie.com/embed/"]')).toHaveCount(1);
  }
});

// The landing page size budget (< 300 KB) is asserted by Lighthouse CI (lighthouserc.json), which measures
// real transfer sizes including lazy-loaded resources.

// Project pages show only the project (decided 2026-11-28): no map, no map JS.
for (const slug of published) {
  test(`/projects/${slug}/ shows the project without the map`, async ({ page }) => {
    await page.goto(`/projects/${slug}/`);
    await expect(page.locator('.panel h1')).toBeVisible();
    await expect(page.locator('.map-frame')).toHaveCount(0);
  });
}

test('clicking a landmark on the landing map flies there and opens its project', async ({ page }) => {
  await openLiveMap(page);
  const link = page.locator('.map-landmarks a[href^="/projects/"]').first();
  const href = (await link.getAttribute('href'))!;
  const before = (await link.boundingBox())!;
  await link.click();
  // The flight: the landmark moves across the screen before the new page loads (plain navigation would not).
  await expect.poll(async () => (await link.boundingBox())?.x ?? before.x).not.toBeCloseTo(before.x, 0);
  await expect(page).toHaveURL(new RegExp(`${href}$`), { timeout: 5_000 });
  await expect(page.locator('.panel h1')).toBeVisible();
});

test('a project page reads in full without JS', async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto(`/projects/${published[0]}/`);
  await expect(page.locator('.panel h1')).toBeVisible();
  await context.close();
});

// Phase 2.5 gate: the map works with the keyboard alone.
/** Press Tab (or Shift+Tab) until the focused element matches `selector`; fails after `max` presses. */
async function tabTo(page: import('@playwright/test').Page, selector: string, { back = false, max = 60 } = {}) {
  for (let i = 0; i < max; i++) {
    if (await page.evaluate((s) => document.activeElement?.matches(s) ?? false, selector)) return;
    await page.keyboard.press(back ? 'Shift+Tab' : 'Tab');
  }
  throw new Error(`Tab never reached ${selector}`);
}

const firstLandmarkX = async (page: import('@playwright/test').Page) =>
  (await page.locator('.map-landmarks li').first().boundingBox())!.x;

test('keyboard only: pan and zoom the map, then open a landmark with Enter', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' }); // jumps instead of animations, so positions read at once
  await openLiveMap(page);

  // The canvas is a named tab stop; = zooms, arrows pan, 0 goes back to the whole map (OpenSeadragon keys).
  await tabTo(page, '.openseadragon-canvas');
  await expect(page.locator('.openseadragon-canvas')).toHaveAttribute('aria-label', /arrow keys/);
  // The first landmark (the Watchtower) is right of centre: zooming in pushes it further right, panning right
  // moves it left. Directions, not just "moved", so a zoom still settling can't pass for a pan.
  const home = await firstLandmarkX(page);
  await page.keyboard.press('=');
  await expect.poll(() => firstLandmarkX(page)).toBeGreaterThan(home + 5);
  await page.waitForTimeout(400); // OpenSeadragon's key zoom runs for ~200 ms; read the settled position
  const zoomed = await firstLandmarkX(page);
  await page.keyboard.press('ArrowRight');
  await expect.poll(() => firstLandmarkX(page)).toBeLessThan(zoomed - 20);
  await page.keyboard.press('0');
  await expect.poll(() => firstLandmarkX(page)).toBeCloseTo(home, 0);

  // Zoom buttons answer Enter and Space.
  await tabTo(page, '.map-zoom button[aria-label="Zoom in"]');
  await page.keyboard.press('Enter');
  await expect.poll(() => firstLandmarkX(page)).not.toBeCloseTo(home, 0);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Space'); // zoom out, back to the whole map
  await expect.poll(() => firstLandmarkX(page)).toBeCloseTo(home, 0);

  // Back to the landmarks: a visible focus ring, and Enter opens the project.
  await tabTo(page, '.map-landmarks a[href^="/projects/"]', { back: true });
  const href = await page.evaluate(() => document.activeElement!.getAttribute('href'));
  // The site's own ring (global.css: 3px solid), not just the browser default `auto`.
  const ring = await page.evaluate(() => {
    const s = getComputedStyle(document.activeElement!);
    return `${s.outlineStyle} ${s.outlineWidth}`;
  });
  expect(ring).toBe('solid 3px');
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(new RegExp(`${href}$`));
  await expect(page.locator('.panel h1')).toBeVisible();
});

test('reduced motion: Enter on a landmark is a plain link, no flight', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await openLiveMap(page);
  // A flight starts by cancelling the link's default action. Record whether that happened, then stop the
  // navigation so the page stays to be read. (Timing can't tell: with reduced motion a flight would be instant.)
  await page.evaluate(() =>
    document.addEventListener('click', (e) => {
      (window as unknown as { flew: boolean }).flew = e.defaultPrevented;
      e.preventDefault();
    }),
  );
  await tabTo(page, '.map-landmarks a[href^="/projects/"]');
  await page.keyboard.press('Enter');
  expect(await page.evaluate(() => (window as unknown as { flew: boolean }).flew)).toBe(false);
});

// Phase 2.6: phones get the journey path instead of the map and the quest-log grid.
test('phones: the journey replaces the map and the quest log, in journey order', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.locator('.journey')).toBeVisible();
  await expect(page.locator('.quests')).toBeHidden();
  await expect(page.locator('.map-frame')).toBeHidden();
  // Every map landmark is a stop, in JOURNEY order (drafts and link-less regions skipped on both).
  const mapLinks = await page.locator('.map-landmarks a').evaluateAll((as) => as.map((a) => a.getAttribute('href')));
  const stops = await page.locator('.journey a').evaluateAll((as) => as.map((a) => a.getAttribute('href')));
  expect([...stops].sort()).toEqual([...mapLinks].sort());
  const order = regions.filter((r) => JOURNEY.includes(r.id)).sort((a, b) => JOURNEY.indexOf(a.id) - JOURNEY.indexOf(b.id));
  const expected = order.map((r) => (r.projectSlug ? `/projects/${r.projectSlug}/` : r.href)).filter((h) => stops.includes(h!));
  expect(stops).toEqual(expected);
});

test('journey crops centre a landmark and clamp at the map edge', () => {
  // Zoom 3: a landmark at the map centre is centred by 50 %; one in a corner clamps to the edge.
  expect(cropPosition(0.5, 0.5, 0.64)).toBe('50.0% 50.0%');
  expect(cropPosition(0, 0, 0.64)).toBe('0.0% 0.0%');
  expect(cropPosition(1, 1, 0.64)).toBe('100.0% 100.0%');
  // x 1/3: background offset (C - 3C) * p must put x * 3C = C at C/2, so p = 0.25.
  expect(cropPosition(1 / 3, 0.5, 0.64).split(' ')[0]).toBe('25.0%');
});

test('desktop: the quest log grid shows and the journey does not', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.quests')).toBeVisible();
  await expect(page.locator('.journey')).toBeHidden();
});

test('only the two Latin font files are preloaded, and they exist', async ({ page, request }) => {
  // The Hungarian and Romanian letters are a separate file that only pages using them fetch.
  await page.goto('/');
  const hrefs = await page.locator('link[rel="preload"][as="font"]').evaluateAll((ls) => ls.map((l) => l.getAttribute('href')!));
  expect(hrefs).toHaveLength(2);
  // Each preloaded file must be the src of a Latin @font-face (unicode-range starting U+0000-00FF), not hu-ro:
  // Base.astro relies on Astro keeping the variant order of astro.config.mjs.
  const html = await page.content();
  for (const href of hrefs) {
    const face = html.split('@font-face').find((f) => f.includes(href));
    expect(face, href).toMatch(/unicode-range:\s*U\+0000-00FF/);
  }
  for (const href of hrefs) {
    const res = await request.get(href);
    expect(res.status()).toBe(200);
    expect((await res.body()).length).toBeLessThan(60 * 1024); // Latin files are 15-48 KB
  }
});

// Phase 3.2: fog of war. Expected fog comes from the content: each published project's region is under mist, each
// draft's region under dense fog, plus the Keep (no project yet); the Capital and the Harbor are never fogged.
const regionOf = (f: string) =>
  readFileSync(new URL(f, projectDir), 'utf8').match(/^regionId:\s*(\S+)/m)?.[1] as string;
const mdx = readdirSync(projectDir).filter((f) => f.endsWith('.mdx'));
const mistRegions = mdx.filter((f) => !isDraftSource(readFileSync(new URL(f, projectDir), 'utf8'))).map(regionOf);
const denseRegions = [...mdx.filter((f) => isDraftSource(readFileSync(new URL(f, projectDir), 'utf8'))).map(regionOf), 'keep'];

test('fog: drafts and the Keep are under dense fog, published landmarks under mist, also without JS', async ({ request }) => {
  const html = await (await request.get('/')).text(); // the server-rendered map, before any JS
  const fogged = (cls: string) => [...html.matchAll(new RegExp(`class="${cls}" data-region="([a-z-]+)"`, 'g'))].map((m) => m[1]);
  expect(fogged('dense').sort()).toEqual([...denseRegions].sort());
  expect(fogged('mist').sort()).toEqual([...mistRegions].sort());
  expect(html).not.toMatch(/data-region="(capital|harbor)"/);
});

test('fog: visiting a project clears its mist for the session, and the fog follows the zoom', async ({ page }) => {
  await page.goto(`/projects/${published[0]}/`);
  await openLiveMap(page);
  const visitedRegion = regions.find((r) => r.projectSlug === published[0])!.id;
  await expect(page.locator(`.map-fog [data-region="${visitedRegion}"]`)).toHaveClass(/cleared/);
  // The others keep their mist.
  for (const id of mistRegions.filter((r) => r !== visitedRegion)) {
    await expect(page.locator(`.map-fog [data-region="${id}"]`)).not.toHaveClass(/cleared/);
  }
  // The fog is an OpenSeadragon overlay: zooming in makes a patch larger on screen.
  const patch = page.locator(`.map-fog [data-region="${denseRegions[0]}"]`);
  const before = (await patch.boundingBox())!.width;
  await page.getByRole('button', { name: 'Zoom in' }).click();
  await expect.poll(async () => (await patch.boundingBox())!.width).toBeGreaterThan(before * 1.3);
});

test('fog: each mist patch stays centred on its landmark, before and after zooming', async ({ page }) => {
  await openLiveMap(page);
  const id = mistRegions[0];
  const name = i18n('en').t.regions[regions.find((r) => r.id === id)!.id];
  const centre = async (sel: string) => {
    const b = (await page.locator(sel).first().boundingBox())!;
    return { x: b.x + b.width / 2, y: b.y + b.height / 2 };
  };
  const aligned = async () => {
    const [fog, mark] = [await centre(`.map-fog [data-region="${id}"]`), await centre(`.map-landmarks li:has(a:text-is("${name}"))`)];
    return Math.hypot(fog.x - mark.x, fog.y - mark.y);
  };
  expect(await aligned()).toBeLessThan(3);
  await page.getByRole('button', { name: 'Zoom in' }).click();
  await page.waitForTimeout(1500); // the zoom animation (1.2 s)
  expect(await aligned()).toBeLessThan(3);
});

test('fog: a stored visit list that is not a list never stops the map', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('visited-regions', '{}'));
  await openLiveMap(page); // waits for the live, fully loaded map
  await page.goto(`/projects/${published[0]}/`); // and the project page replaces it with a real list
  expect(await page.evaluate(() => sessionStorage.getItem('visited-regions'))).toContain('[');
});

test('fog: clicks pass through, and reduced motion turns off the clearing fade', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await openLiveMap(page);
  await expect(page.locator('.map-fog')).toHaveCSS('pointer-events', 'none');
  await expect(page.locator('.map-fog .mist').first()).toHaveCSS('transition-duration', '0s');
});

// Phase 3.3: link previews, sitemap, robots.txt and structured data.
/** Width and height of a baseline or progressive JPEG, read from its SOF marker. */
function jpegSize(buf: Buffer): { width: number; height: number } {
  let i = 2; // after the SOI marker
  while (i < buf.length) {
    const marker = buf[i + 1];
    if (marker >= 0xc0 && marker <= 0xc3) return { height: buf.readUInt16BE(i + 5), width: buf.readUInt16BE(i + 7) };
    i += 2 + buf.readUInt16BE(i + 2);
  }
  throw new Error('no SOF marker: not a JPEG');
}

for (const [path, card] of LANGS.flatMap((l) => [['/', 'home'], ['/cv/', 'cv']].map(([p, c]) => [i18n(l).href(p), c + i18n(l).suffix]))) {
  test(`${path} has a 1200 x 630 link-preview card`, async ({ page, request }) => {
    await page.goto(path);
    const expected = new URL(`/og/${card}.jpg`, site).href; // on the configured site, like the other OG URLs
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute('content', expected);
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute('content', 'summary_large_image');
    const res = await request.get(`/og/${card}.jpg`);
    expect(res.headers()['content-type']).toContain('image/jpeg');
    expect(jpegSize(await res.body())).toEqual({ width: 1200, height: 630 });
    // The card's source page is removed after the screenshot: only the image is deployed.
    expect((await request.get(`/og/${card}/`)).status()).toBe(404);
  });
}

test('sitemap.xml lists exactly the real pages, and robots.txt points to it', async ({ request }) => {
  const xml = await (await request.get('/sitemap.xml')).text();
  const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  // Every page the build made (dist/**/index.html; the 404 page is dist/404.html, the cards are removed): a page
  // missing from the sitemap fails, as does a draft, the 404 or a card in it.
  const dist = new URL('../dist/', import.meta.url);
  const pages = readdirSync(dist, { recursive: true, encoding: 'utf8' })
    .filter((f) => f.replaceAll('\\', '/').endsWith('index.html'))
    .map((f) => `/${f.replaceAll('\\', '/').replace(/index\.html$/, '')}`);
  expect(pages.length).toBeGreaterThan(3);
  expect(locs.sort()).toEqual(pages.map((p) => new URL(p, site).href).sort());
  for (const p of pages) expect((await request.get(p)).status()).toBe(200);
  const robots = await (await request.get('/robots.txt')).text();
  expect(robots).toContain(`Sitemap: ${new URL('/sitemap.xml', site).href}`);
});

test('the landing page describes the person for search engines (JSON-LD)', async ({ page }) => {
  await page.goto('/');
  const data = JSON.parse((await page.locator('script[type="application/ld+json"]').textContent()) ?? '');
  const cvName = readFileSync(new URL('../src/content/cv.yaml', import.meta.url), 'utf8').match(/^name:\s*(.+)$/m)?.[1];
  expect(data['@type']).toBe('Person');
  expect(data.name).toBe(cvName);
  // The headline describes the person; it must not be published as a job title.
  expect(data.description).toBeTruthy();
  expect(data).not.toHaveProperty('jobTitle');
  expect(data.url).toBe(new URL('/', site).href);
  expect(data.sameAs.length).toBeGreaterThan(0);
  expect(data.sameAs.every((u: string) => u.startsWith('https://'))).toBe(true);
});
