import { defineConfig, fontProviders } from 'astro/config';
import mdx from '@astrojs/mdx';
import preact from '@astrojs/preact';
import { DEFAULT_LANG, LANGS } from './src/lib/i18n.ts';

// SITE_URL is set per environment (CI: the repo variable, https://borbmaty.com). || not ??: CI passes an empty string when the variable is unset.
const site = process.env.SITE_URL || 'http://localhost:4321';

// Fontsource's Latin unicode range (from the packages' CSS).
const LATIN = 'U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD';
// The Hungarian and Romanian letters outside it: Ăă Őő Űű ȘșȚț. Fontsource's latin-ext files have ~90 KB of other letters,
// too much for the landing budget, so src/assets/fonts/ holds 6 KB subsets of them (SIL OFL 1.1, like the originals). Made
// for Inter (and the same way for Cinzel) with fonttools 4.60.1 + brotli 1.1.0:
//   pyftsubset inter-latin-ext-wght-normal.woff2 --unicodes=<HU_RO> --flavor=woff2 --layout-features='*'
const HU_RO = 'U+0102-0103, U+0150-0151, U+0170-0171, U+0218-021B';

/** The Latin file (Fontsource) and the hu-ro subset of one font weight, as local-provider variants. */
const latin = (fontsource, subset, weight) => [
  { src: [fontsource], weight, style: 'normal', unicodeRange: LATIN.split(', ') },
  { src: [`./src/assets/fonts/${subset}`], weight, style: 'normal', unicodeRange: HU_RO.split(', ') },
];

export default defineConfig({
  site,
  output: 'static',
  // Pages build to <path>/index.html, so URLs end in /. 'always' makes dev reject slash-less links,
  // which would otherwise cost a redirect per click on Cloudflare Pages.
  trailingSlash: 'always',
  // Gives every component Astro.currentLocale, read from the URL (src/lib/i18n.ts). English has no prefix.
  i18n: { locales: [...LANGS], defaultLocale: DEFAULT_LANG },
  integrations: [mdx(), preact()],
  // Astro's Fonts API serves the fonts and generates metric-matched fallbacks (size-adjust etc.), so text keeps its
  // size when the web font swaps in: no layout shift (Lighthouse CLS was 0.29). The local provider reads the .woff2
  // files from the @fontsource packages, pinned in pnpm-lock.yaml, so builds are reproducible and need no network
  // (the fontsource and npm providers fetch from a CDN at build time). display defaults to swap.
  fonts: [
    {
      provider: fontProviders.local(),
      name: 'Inter Variable',
      cssVariable: '--font-body',
      fallbacks: ['system-ui', 'sans-serif'],
      options: { variants: [latin('@fontsource-variable/inter/files/inter-latin-wght-normal.woff2', 'inter-hu-ro-wght-normal.woff2', '100 900')].flat() },
    },
    {
      provider: fontProviders.local(),
      name: 'Cinzel',
      cssVariable: '--font-display',
      fallbacks: ['Georgia', 'serif'],
      options: { variants: [latin('@fontsource/cinzel/files/cinzel-latin-600-normal.woff2', 'cinzel-hu-ro-600-normal.woff2', 600)].flat() },
    },
  ],
});
