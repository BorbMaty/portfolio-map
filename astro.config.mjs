import { defineConfig, fontProviders } from 'astro/config';
import mdx from '@astrojs/mdx';
import preact from '@astrojs/preact';

// SITE_URL is set per environment (domain not chosen yet). || not ??: CI passes an empty string when the variable is unset.
const site = process.env.SITE_URL || 'http://localhost:4321';

export default defineConfig({
  site,
  output: 'static',
  // Pages build to <path>/index.html, so URLs end in /. 'always' makes dev reject slash-less links,
  // which would otherwise cost a redirect per click on Cloudflare Pages.
  trailingSlash: 'always',
  integrations: [mdx(), preact()],
  // Astro's Fonts API self-hosts the files (downloaded at build time) and generates metric-matched fallbacks
  // (size-adjust etc.), so text keeps its size when the web font swaps in: no layout shift (Lighthouse CLS was 0.29).
  // display defaults to swap. latin-ext covers Hungarian and Romanian letters (ő, ű, ș, ț).
  fonts: [
    {
      provider: fontProviders.fontsource(),
      name: 'Inter',
      cssVariable: '--font-body',
      weights: ['100 900'], // variable font
      styles: ['normal'],
      subsets: ['latin', 'latin-ext'],
      fallbacks: ['system-ui', 'sans-serif'],
    },
    {
      provider: fontProviders.fontsource(),
      name: 'Cinzel',
      cssVariable: '--font-display',
      weights: [600],
      styles: ['normal'],
      subsets: ['latin', 'latin-ext'],
      fallbacks: ['Georgia', 'serif'],
    },
  ],
});
