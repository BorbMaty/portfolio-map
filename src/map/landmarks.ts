/**
 * The map's landmarks: regions that lead somewhere (published projects, or a fixed href like the Capital and
 * Harbor), with the label and link the map shows. Shared by the landing page and the project pages.
 */
import { getProjects } from '../lib/content';
import { i18n } from '../lib/i18n';
import type { FogPatch, Landmark } from './MapIsland';
import { regions } from './regions';

/**
 * All landmarks shown on the map, in regions.ts order, named and linked in the page's language.
 * @param locale `Astro.currentLocale`
 */
export async function getLandmarks(locale: string | undefined): Promise<Landmark[]> {
  const { t, href } = i18n(locale);
  const projects = await getProjects(locale);
  return regions.flatMap((r) => {
    const project = projects.find((p) => p.data.slug === r.projectSlug);
    const name = t.regions[r.id];
    if (project) return [{ ...r, name, label: project.data.title, href: href(`/projects/${project.data.slug}/`) }];
    if (r.href) return [{ ...r, name, label: r.id === 'capital' ? t.about.title : t.nav.contact, href: href(r.href) }];
    return [];
  });
}

/**
 * Fog of war (phase 3.2), one patch per region that is not open ground:
 * - dense over regions with nothing to show yet: unpublished (draft) projects and the Keep, so their models in the
 *   render stay hidden until the project is published (publishing clears it, no re-render);
 * - mist over each published project's landmark, which clears once its page has been visited (sessionStorage,
 *   ProjectPage.astro). The landmark stays visible through the mist and its label always sits on top.
 * The Capital and the Harbor (About, Contact) are never fogged.
 */
export async function getFog(): Promise<FogPatch[]> {
  const published = new Set((await getProjects()).map((p) => p.data.slug));
  return regions.flatMap((r): FogPatch[] => {
    if (r.projectSlug && published.has(r.projectSlug)) return [{ id: r.id, x: r.x, y: r.y, density: 'mist' }];
    if (r.projectSlug || !r.href) return [{ id: r.id, x: r.x, y: r.y, density: 'dense' }];
    return [];
  });
}
