import { getCollection, getEntry, type CollectionEntry } from 'astro:content';
import { DEFAULT_LANG, i18n } from './i18n';

/** A project in one language: its data, and the entry whose MDX body to render. */
export interface Project {
  data: CollectionEntry<'projects'>['data'];
  source: CollectionEntry<'projects'> | CollectionEntry<'projectTexts'>;
}

/** Throws unless a translated list has as many items as the English one: items are matched by position. */
function sameLength(where: string, translated: readonly unknown[], english: readonly unknown[]) {
  if (translated.length !== english.length) {
    throw new Error(`${where}: ${translated.length} items, the English file has ${english.length}`);
  }
}

/** The numbers in a metric value, with a decimal comma read as a point: "70,9 fps" -> ["70.9"]. */
const numbers = (value: string) => (value.match(/\d+(?:[.,]\d+)?/g) ?? []).map((n) => n.replace(',', '.')).join(' ');

/** The English project data with its text replaced by a translation. Throws if the two files do not match. */
function translate(en: Project['data'], text: CollectionEntry<'projectTexts'>): Project['data'] {
  const { heroAlt, galleryAlts, links, metrics, ...rest } = text.data;
  sameLength(`${text.id} links`, links, en.links);
  sameLength(`${text.id} galleryAlts`, galleryAlts, en.gallery);
  sameLength(`${text.id} metrics`, metrics, en.metrics);
  metrics.forEach((m, i) => {
    if (numbers(m.value) !== numbers(en.metrics[i].value)) {
      throw new Error(`${text.id}: "${m.value}" has other numbers than the English "${en.metrics[i].value}"`);
    }
  });
  return {
    ...en,
    ...rest,
    metrics,
    links: en.links.map((l, i) => ({ ...l, label: links[i] })),
    hero: { ...en.hero, alt: heroAlt },
    gallery: en.gallery.map((g, i) => ({ ...g, alt: galleryAlts[i] })),
  };
}

/**
 * Projects sorted by `order`; drafts are visible in `astro dev` and excluded from production builds.
 * @param locale `Astro.currentLocale`. A published project without a translation fails the build; a draft stays English.
 */
export async function getProjects(locale?: string): Promise<Project[]> {
  const { lang } = i18n(locale);
  const all = await getCollection('projects', ({ data }) => !(import.meta.env.PROD && data.draft));
  all.sort((a, b) => a.data.order - b.data.order);
  return Promise.all(
    all.map(async (p) => {
      if (lang === DEFAULT_LANG) return { data: p.data, source: p };
      const text = await getEntry('projectTexts', `${lang}/projects/${p.data.slug}`);
      if (text) return { data: translate(p.data, text), source: text };
      if (p.data.draft) return { data: p.data, source: p };
      throw new Error(`src/content/${lang}/projects/${p.data.slug}.mdx is missing`);
    }),
  );
}

/** True for real URLs; TODO placeholders in cv.yaml are rendered as plain text instead of broken links. */
export const isUrl = (href: string) => /^https?:\/\//.test(href);

/** True when `email` looks like an address (so we never emit `mailto:TODO(Mara)`). */
export const isEmail = (email: string) => /^[^\s@]+@[^\s@]+$/.test(email);

/**
 * Download filename for cv.pdf, e.g. "Mátyás-Levente Borbáth" -> "Matyas-Levente-Borbath-CV.pdf".
 * Accents are stripped (NFD + removing combining marks) because some mail and download tools mangle non-ASCII names.
 */
export const cvPdfName = (name: string) =>
  `${name.normalize('NFD').replace(/[̀-ͯ]/g, '').trim().replace(/\s+/g, '-')}-CV.pdf`;

/**
 * The CV from `src/content/cv.yaml`, in the page's language. Throws if a file is missing, or if a translation's lists do
 * not match the English ones, so the build fails loudly.
 * @param locale `Astro.currentLocale`
 */
export async function getCv(locale?: string) {
  const { lang } = i18n(locale);
  const entry = await getEntry('cv', 'cv');
  if (!entry) throw new Error('src/content/cv.yaml not found or failed to load');
  if (lang === DEFAULT_LANG) return entry.data;
  const text = await getEntry('cvTexts', `${lang}/cv`);
  if (!text) throw new Error(`src/content/${lang}/cv.yaml not found or failed to load`);
  for (const key of ['education', 'experience', 'volunteering', 'publications', 'awards', 'skills', 'languages'] as const) {
    sameLength(`${text.id} ${key}`, text.data[key], entry.data[key]);
  }
  for (const key of ['education', 'experience', 'volunteering'] as const) {
    text.data[key].forEach((e, i) => sameLength(`${text.id} ${key} ${i + 1} details`, e.details, entry.data[key][i].details));
  }
  text.data.skills.forEach((s, i) => sameLength(`${text.id} skills ${i + 1} items`, s.items, entry.data.skills[i].items));
  return { ...entry.data, ...text.data };
}
