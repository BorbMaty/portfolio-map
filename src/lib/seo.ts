/**
 * Structured data for search engines (phase 3.3): a schema.org Person on the landing page, so a search for the name
 * can show a richer result (headline, profiles). Built from cv.yaml only, like every other fact on the site.
 */
import { getCv, isUrl } from './content';

type Cv = Awaited<ReturnType<typeof getCv>>;

/**
 * The landing page's schema.org Person.
 * @param cv the CV data (cv.yaml)
 * @param site the site's URL (astro.config.mjs `site`)
 * @returns a JSON-LD object for Base.astro's `jsonLd`
 */
export function personJsonLd(cv: Cv, site: URL | undefined) {
  return {
    '@context': 'https://schema.org',
    '@type': 'Person',
    name: cv.name,
    // Not jobTitle: the headline is not a job held.
    description: cv.headline,
    url: site?.href,
    // Profiles that are the same person (GitHub, LinkedIn); TODO placeholders are left out.
    sameAs: cv.links.map((l) => l.href).filter(isUrl),
  };
}
