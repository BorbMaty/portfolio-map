/**
 * Languages of the site: the list, the interface text and the URL prefixes. English has no prefix (/cv/), every other
 * language does (/hu/cv/). Project and CV text lives in src/content/, not here.
 * Self-contained on purpose: astro.config.mjs and the tests import this file directly in Node.
 */

/** Every published language. Adding one here makes TypeScript require its dictionary below, and builds its pages. */
export const LANGS = ['en'] as const;
export type Lang = (typeof LANGS)[number];
export const DEFAULT_LANG: Lang = 'en';

const en = {
  story: 'I build software that sees, simulates and monitors the physical world.',
  viewCv: 'View CV',
  downloadCv: 'Download CV (PDF)',
  nav: {
    skip: 'Skip to content',
    label: 'Main',
    map: 'Map',
    projects: 'Projects',
    cv: 'CV',
    contact: 'Contact',
    privacy: 'Privacy',
    nightTheme: 'Night theme',
  },
  home: {
    exploreMap: 'Explore the map',
    mapHeading: 'The map',
    // Named parts, because the middle one is a link (and an array's length would not be type-checked).
    mobileNote: { before: 'On small screens the realm is a journey: ', link: 'follow it', after: ' below.' },
    questLog: 'Quest log',
    journey: 'Journey through the realm',
    email: 'Email',
  },
  map: {
    canvas: 'Map: drag or use the arrow keys to pan',
    zoomIn: 'Zoom in',
    zoomOut: 'Zoom out',
  },
  /** Region names by id (src/map/regions.ts). */
  regions: {
    watchtower: 'The Watchtower',
    homestead: 'The Homestead',
    'harvest-fields': 'Harvest Fields',
    observatory: 'The Observatory',
    capital: 'Capital',
    village: 'Village',
    harbor: 'Harbor',
    keep: "Warchief's Keep",
  },
  project: {
    stack: 'Tech stack',
    role: 'Role',
    period: 'Period',
    links: 'Links',
    playVideo: 'Play video',
    gallery: 'Gallery',
    viewer: 'Image viewer',
    close: 'Close',
    previous: 'Previous image',
    next: 'Next image',
  },
  cv: {
    title: 'CV',
    description: (name: string, headline: string) => `CV of ${name}: ${headline}.`,
    summary: 'Summary',
    projects: 'Projects',
    stack: 'Stack',
    experience: 'Experience',
    education: 'Education',
    publications: 'Publications',
    awards: 'Awards',
    volunteering: 'Leadership and volunteering',
    skills: 'Skills',
    languages: 'Languages',
  },
  about: {
    title: 'About',
    description: (name: string, headline: string) => `About ${name}: ${headline}.`,
    readCv: 'Read the full CV',
    // Keep this true: update it when the site stores something new or embeds a third-party service.
    privacy: {
      heading: 'Privacy',
      intro: 'This site sets no cookies and has no ads or accounts.',
      analytics:
        'Visits are counted with Cloudflare Web Analytics, which uses no cookies. Cloudflare also hosts the site, so it processes technical data such as your IP address to deliver the pages.',
      storage:
        'Your day or night theme choice is saved in your browser. The map regions you have visited are remembered only until you close the tab. These saved values are not sent anywhere.',
    },
  },
};

/** The shape every language must fill in: a missing text is a type error, so it fails the build. */
export type Strings = typeof en;
export type RegionId = keyof Strings['regions'];

const dictionaries: Record<Lang, Strings> = { en };

/**
 * Everything a component needs to render in the page's language.
 * @param locale `Astro.currentLocale` (from the URL; undefined counts as English)
 * @returns `lang`, the interface texts `t`, and `href`, which adds the language prefix to a site path ("/cv/")
 */
export function i18n(locale: string | undefined) {
  const lang = LANGS.find((l) => l === locale) ?? DEFAULT_LANG;
  const prefix = langParam(lang);
  return { lang, t: dictionaries[lang], href: (path: string) => (prefix ? `/${prefix}${path}` : path) };
}

/** The `[...lang]` route parameter of a language: undefined (no URL segment) for English. */
export const langParam = (lang: Lang) => (lang === DEFAULT_LANG ? undefined : lang);

/** getStaticPaths for the pages under src/pages/[...lang]/: one per language. */
export const langPaths = () => LANGS.map((lang) => ({ params: { lang: langParam(lang) } }));
