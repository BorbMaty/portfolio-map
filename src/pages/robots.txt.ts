/**
 * /robots.txt (phase 3.3): every crawler may read everything, and here is the sitemap. A static endpoint rather than a
 * file in public/, so the sitemap URL follows SITE_URL (pages.dev now, a name domain later).
 */
import type { APIRoute } from 'astro';

export const GET: APIRoute = ({ site }) => {
  if (!site) throw new Error('robots.txt needs `site` (SITE_URL) in astro.config.mjs');
  const body = `User-agent: *\nAllow: /\n\nSitemap: ${new URL('/sitemap.xml', site).href}\n`;
  // The header only applies in `astro dev`: the built file is served by its extension (text/plain).
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
};
