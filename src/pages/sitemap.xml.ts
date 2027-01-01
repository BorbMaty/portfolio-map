/**
 * /sitemap.xml (phase 3.3): every real page of the site, for search engines; robots.txt points to it.
 * Built at build time from the same data as the pages: drafts are left out (getProjects), as are the 404 page and the
 * link-preview card pages (removed from dist/ by scripts/build-og.ts). A static endpoint, so no sitemap dependency.
 */
import type { APIRoute } from 'astro';
import { getProjects } from '../lib/content';
import { i18n, LANGS } from '../lib/i18n';

/** The site's pages in every language, as paths (with the trailing slash the site's URLs use). */
async function sitemapPaths(): Promise<string[]> {
  const projects = await getProjects();
  const paths = ['/', '/about/', '/cv/', ...projects.map((p) => `/projects/${p.data.slug}/`)];
  return LANGS.flatMap((lang) => paths.map(i18n(lang).href));
}

export const GET: APIRoute = async ({ site }) => {
  if (!site) throw new Error('sitemap.xml needs `site` (SITE_URL) in astro.config.mjs');
  const urls = (await sitemapPaths()).map((path) => `  <url><loc>${new URL(path, site).href}</loc></url>`);
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.join('\n')}
</urlset>
`;
  // The header only applies in `astro dev`: the built file is served by its extension (Cloudflare: application/xml).
  return new Response(xml, { headers: { 'Content-Type': 'application/xml; charset=utf-8' } });
};
