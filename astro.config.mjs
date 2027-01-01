import { defineConfig, fontProviders } from 'astro/config';
import mdx from '@astrojs/mdx';
import preact from '@astrojs/preact';
import { DEFAULT_LANG, LANGS } from './src/lib/i18n.ts';

// SITE_URL is set per environment (CI: the repo variable, https://borbmaty.com). || not ??: CI passes an empty string when the variable is unset.
const site = process.env.SITE_URL || 'http://localhost:4321';

// Fontsource's unicode ranges (from the packages' CSS): a page downloads latin-ext only when it shows ő, ű, ș, ț etc.
const LATIN = 'U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD';
const LATIN_EXT = 'U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, U+2C60-2C7F, U+A720-A7FF';

/** The latin and latin-ext files of one Fontsource weight, as local-provider variants. */
const latin = (prefix, suffix, weight) => [
  { src: [`${prefix}${suffix}`], weight, style: 'normal', unicodeRange: LATIN.split(', ') },
  { src: [`${prefix}-ext${suffix}`], weight, style: 'normal', unicodeRange: LATIN_EXT.split(', ') },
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
      options: { variants: [latin('@fontsource-variable/inter/files/inter-latin', '-wght-normal.woff2', '100 900')].flat() },
    },
    {
      provider: fontProviders.local(),
      name: 'Cinzel',
      cssVariable: '--font-display',
      fallbacks: ['Georgia', 'serif'],
      options: { variants: [latin('@fontsource/cinzel/files/cinzel-latin', '-600-normal.woff2', 600)].flat() },
    },
  ],
});
