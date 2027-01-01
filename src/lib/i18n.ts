/**
 * Languages of the site: the list, the interface text and the URL prefixes. English has no prefix (/cv/), every other
 * language does (/hu/cv/). Project and CV text lives in src/content/, not here.
 * Self-contained on purpose: astro.config.mjs and the tests import this file directly in Node.
 */

/** Every published language. Adding one here makes TypeScript require its dictionary below, and builds its pages. */
export const LANGS = ['en', 'hu', 'ro'] as const;
export type Lang = (typeof LANGS)[number];
export const DEFAULT_LANG: Lang = 'en';

const en = {
  /** The language's own name, for the switcher. */
  language: 'English',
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
    languages: 'Language',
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
    kicker: 'Curriculum Vitae', // on the link-preview card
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

const hu: Strings = {
  language: 'Magyar',
  story: 'Olyan szoftvereket készítek, amelyek látják, szimulálják és felügyelik a fizikai világot.',
  viewCv: 'Önéletrajz',
  downloadCv: 'Önéletrajz letöltése (PDF)',
  nav: {
    skip: 'Ugrás a tartalomhoz',
    label: 'Fő menü',
    map: 'Térkép',
    projects: 'Projektek',
    cv: 'Önéletrajz',
    contact: 'Kapcsolat',
    privacy: 'Adatvédelem',
    nightTheme: 'Éjszakai téma',
    languages: 'Nyelv',
  },
  home: {
    exploreMap: 'Fedezd fel a térképet',
    mapHeading: 'A térkép',
    mobileNote: { before: 'Kis képernyőn a birodalom egy utazás: ', link: 'járd végig', after: ' lejjebb.' },
    questLog: 'Küldetésnapló',
    journey: 'Utazás a birodalmon át',
    email: 'E-mail',
  },
  map: {
    canvas: 'Térkép: húzással vagy a nyílbillentyűkkel mozgathatod',
    zoomIn: 'Nagyítás',
    zoomOut: 'Kicsinyítés',
  },
  regions: {
    watchtower: 'Az Őrtorony',
    homestead: 'A Tanya',
    'harvest-fields': 'Aratóföldek',
    observatory: 'A Csillagvizsgáló',
    capital: 'Főváros',
    village: 'Falu',
    harbor: 'Kikötő',
    keep: 'A Hadúr vára',
  },
  project: {
    stack: 'Technológiák',
    role: 'Szerep',
    period: 'Időszak',
    links: 'Linkek',
    playVideo: 'Videó lejátszása',
    gallery: 'Galéria',
    viewer: 'Képnézegető',
    close: 'Bezárás',
    previous: 'Előző kép',
    next: 'Következő kép',
  },
  cv: {
    title: 'Önéletrajz',
    kicker: 'Önéletrajz',
    description: (name, headline) => `${name} önéletrajza: ${headline}.`,
    summary: 'Összefoglaló',
    projects: 'Projektek',
    stack: 'Technológiák',
    experience: 'Szakmai tapasztalat',
    education: 'Tanulmányok',
    publications: 'Publikációk',
    awards: 'Tudományos elismerések',
    volunteering: 'Vezetői és önkéntes tevékenység',
    skills: 'Készségek',
    languages: 'Nyelvismeret',
  },
  about: {
    title: 'Rólam',
    description: (name, headline) => `${name} bemutatkozása: ${headline}.`,
    readCv: 'Olvasd el a teljes önéletrajzot',
    privacy: {
      heading: 'Adatvédelem',
      intro: 'Ez az oldal nem használ sütiket, nincsenek rajta hirdetések és felhasználói fiókok.',
      analytics:
        'A látogatásokat a Cloudflare Web Analytics számolja, amely nem használ sütiket. Az oldalt is a Cloudflare szolgálja ki, ezért technikai adatokat, például az IP-címedet is kezeli, hogy az oldalakat eljuttassa hozzád.',
      storage:
        'A választott nappali vagy éjszakai témát a böngésződ menti el. A térképen meglátogatott régiókat csak addig jegyzi meg, amíg be nem zárod a lapot. Ezeket a mentett értékeket az oldal nem küldi el sehova.',
    },
  },
};

const ro: Strings = {
  language: 'Română',
  story: 'Dezvolt software care vede, simulează și monitorizează lumea fizică.',
  viewCv: 'Vezi CV-ul',
  downloadCv: 'Descarcă CV-ul (PDF)',
  nav: {
    skip: 'Sari la conținut',
    label: 'Meniu principal',
    map: 'Hartă',
    projects: 'Proiecte',
    cv: 'CV',
    contact: 'Contact',
    privacy: 'Confidențialitate',
    nightTheme: 'Temă de noapte',
    languages: 'Limbă',
  },
  home: {
    exploreMap: 'Explorează harta',
    mapHeading: 'Harta',
    mobileNote: { before: 'Pe ecranele mici, tărâmul este o călătorie: ', link: 'urmeaz-o', after: ' mai jos.' },
    questLog: 'Jurnalul misiunilor',
    journey: 'Călătorie prin tărâm',
    email: 'E-mail',
  },
  map: {
    canvas: 'Hartă: trage sau folosește tastele săgeată pentru a o deplasa',
    zoomIn: 'Mărește',
    zoomOut: 'Micșorează',
  },
  regions: {
    watchtower: 'Turnul de veghe',
    homestead: 'Gospodăria',
    'harvest-fields': 'Lanurile',
    observatory: 'Observatorul',
    capital: 'Capitala',
    village: 'Satul',
    harbor: 'Portul',
    keep: 'Cetatea Căpeteniei',
  },
  project: {
    stack: 'Tehnologii',
    role: 'Rol',
    period: 'Perioadă',
    links: 'Linkuri',
    playVideo: 'Redă videoclipul',
    gallery: 'Galerie',
    viewer: 'Vizualizator de imagini',
    close: 'Închide',
    previous: 'Imaginea anterioară',
    next: 'Imaginea următoare',
  },
  cv: {
    title: 'CV',
    kicker: 'Curriculum Vitae',
    description: (name, headline) => `CV-ul lui ${name}: ${headline}.`,
    summary: 'Rezumat',
    projects: 'Proiecte',
    stack: 'Tehnologii',
    experience: 'Experiență profesională',
    education: 'Studii',
    publications: 'Publicații',
    awards: 'Premii',
    volunteering: 'Leadership și voluntariat',
    skills: 'Competențe',
    languages: 'Limbi',
  },
  about: {
    title: 'Despre mine',
    description: (name, headline) => `Despre ${name}: ${headline}.`,
    readCv: 'Citește CV-ul complet',
    privacy: {
      heading: 'Confidențialitate',
      intro: 'Acest site nu folosește cookie-uri și nu are reclame sau conturi.',
      analytics:
        'Vizitele sunt numărate cu Cloudflare Web Analytics, care nu folosește cookie-uri. Cloudflare găzduiește și site-ul, așa că prelucrează date tehnice, cum ar fi adresa ta IP, pentru a livra paginile.',
      storage:
        'Tema de zi sau de noapte pe care o alegi este salvată în browserul tău. Regiunile vizitate pe hartă sunt reținute doar până când închizi fila. Aceste valori salvate nu sunt trimise nicăieri.',
    },
  },
};

const dictionaries: Record<Lang, Strings> = { en, hu, ro };

/**
 * Everything a component needs to render in the page's language.
 * @param locale `Astro.currentLocale` (from the URL; undefined counts as English)
 * @returns `lang`; the interface texts `t`; `href`, which adds the language prefix to a site path ("/cv/"); `path`, which
 *   removes it again; and `suffix` for per-language files ("" or "-hu": cv.pdf, cv-hu.pdf)
 */
export function i18n(locale: string | undefined) {
  const lang = LANGS.find((l) => l === locale) ?? DEFAULT_LANG;
  const param = langParam(lang);
  const prefix = param ? `/${param}` : '';
  return {
    lang,
    t: dictionaries[lang],
    href: (path: string) => prefix + path,
    path: (pathname: string) => pathname.slice(prefix.length),
    suffix: param ? `-${param}` : '',
  };
}

/** The `[...lang]` route parameter of a language: undefined (no URL segment) for English. */
export const langParam = (lang: Lang) => (lang === DEFAULT_LANG ? undefined : lang);

/** getStaticPaths for the pages under src/pages/[...lang]/: one per language. */
export const langPaths = () => LANGS.map((lang) => ({ params: { lang: langParam(lang) } }));
