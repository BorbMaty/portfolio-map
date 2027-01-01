/**
 * Content collections: the single source of truth for project pages, the quest log, /cv and the PDF.
 * Astro 7 loader API (the old `src/content/config.ts` location is gone since Astro 5).
 */
import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';
import { isDraftSource } from './lib/draft';

// Production builds never load drafts: Astro only deletes an original image after transforming it, so an
// image imported by an unrendered draft would still be copied into dist/. `astro dev` keeps drafts visible.
// `?raw` reads the files as text (no MDX compile, no Node types needed); same frontmatter check as the tests.
const projectSources = import.meta.glob<string>('./content/projects/*.mdx', { query: '?raw', import: 'default', eager: true });
const draftFiles = import.meta.env.PROD
  ? Object.entries(projectSources)
      .filter(([, src]) => isDraftSource(src))
      .map(([path]) => path.split('/').pop()!)
  : [];

const projects = defineCollection({
  loader: glob({ pattern: ['*.mdx', ...draftFiles.map((f) => `!${f}`)], base: './src/content/projects' }),
  // `image` validates and imports local images so astro:assets can emit AVIF/WebP + srcset.
  schema: ({ image }) =>
    z.object({
      title: z.string(),
      slug: z.string().regex(/^[a-z0-9-]+$/, 'kebab-case only, used in /projects/<slug>'),
      regionId: z.enum(['homestead', 'watchtower', 'harvest-fields', 'observatory', 'village', 'keep']),
      weight: z.enum(['flagship', 'medium', 'small']),
      order: z.number(),
      pitch: z.string().max(120),
      period: z.string(),
      role: z.string(),
      stack: z.array(z.string()),
      metrics: z.array(z.object({ label: z.string(), value: z.string() })).max(4),
      links: z.array(
        z.object({
          label: z.string(),
          href: z.string(),
          kind: z.enum(['repo', 'docs', 'video', 'live']),
        }),
      ),
      // Image heroes are imported files; YouTube heroes carry the video id in `src` and an optional poster image.
      hero: z.discriminatedUnion('kind', [
        z.object({ kind: z.literal('image'), src: image(), alt: z.string().trim().min(1) }),
        z.object({
          kind: z.literal('youtube'),
          // YouTube ids are 11 chars of [A-Za-z0-9_-]; a placeholder or a pasted URL fails the build here.
          src: z.string().regex(/^[\w-]{11}$/, 'YouTube video id (11 characters), not a URL or placeholder'),
          alt: z.string().trim().min(1),
          poster: image().optional(),
        }),
      ]),
      // Screenshots shown under the body, in this order. Alt text is required here and on heroes: an empty or blank alt
      // fails the build. strict(): an unquoted comma in a { src, alt } flow mapping splits the alt into a stray key,
      // which zod would otherwise drop silently.
      gallery: z.array(z.object({ src: image(), alt: z.string().trim().min(1) }).strict()).default([]),
      draft: z.boolean().default(false),
    }),
});

// A job or volunteer role on the CV.
const role = z.object({ title: z.string(), org: z.string(), period: z.string(), details: z.array(z.string()) });

const cvSchema = z.object({
  name: z.string(),
  headline: z.string(),
  location: z.string(),
  email: z.string(),
  links: z.array(z.object({ label: z.string(), href: z.string() })),
  summary: z.string(),
  education: z.array(
    z.object({ degree: z.string(), school: z.string(), period: z.string(), details: z.array(z.string()) }),
  ),
  skills: z.array(z.object({ group: z.string(), items: z.array(z.string()) })),
  experience: z.array(role),
  // Optional sections: an empty list hides the section on /cv and in the PDF.
  volunteering: z.array(role).default([]),
  publications: z
    .array(z.object({ title: z.string(), authors: z.string(), venue: z.string(), year: z.string(), note: z.string().optional() }))
    .default([]),
  awards: z.array(z.object({ title: z.string(), year: z.string() })).default([]),
  languages: z.array(z.object({ name: z.string(), level: z.string() })),
});

const cv = defineCollection({ loader: glob({ pattern: 'cv.yaml', base: './src/content' }), schema: cvSchema });

// Translations, in src/content/<lang>/: text only. Facts that are the same in every language (links, images, stack,
// order, draft) stay in the English files; lib/content.ts merges the two and checks that they match.
const cvTexts = defineCollection({
  loader: glob({ pattern: '*/cv.yaml', base: './src/content' }),
  schema: cvSchema.omit({ email: true, links: true }).strict(),
});
const projectTexts = defineCollection({
  // A draft's translation is left out too: it may import the same images (see draftFiles).
  loader: glob({ pattern: ['*/projects/*.mdx', ...draftFiles.map((f) => `!*/projects/${f}`)], base: './src/content' }),
  schema: z
    .object({
      title: z.string(),
      pitch: z.string().max(120),
      period: z.string(),
      role: z.string(),
      metrics: z.array(z.object({ label: z.string(), value: z.string() })),
      /** Labels of the English file's links, in the same order. */
      links: z.array(z.string()),
      heroAlt: z.string().trim().min(1),
      /** Alt texts of the English file's gallery, in the same order. */
      galleryAlts: z.array(z.string().trim().min(1)).default([]),
    })
    .strict(),
});

export const collections = { projects, projectTexts, cv, cvTexts };
