import { statSync, readFileSync } from 'node:fs';
import { dirname, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SEO_LANDING_PAGES } from '../src/data/seoLandingPages.js';
import { SEO_PAGES } from '../src/data/seoConfig.js';

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const distDirectory = resolve(projectRoot, 'dist');
const html = readFileSync(resolve(distDirectory, 'index.html'), 'utf8');
const references = [...html.matchAll(/(?:src|href)="([^"]+)"/g)]
  .map(([, reference]) => reference)
  .filter((reference) => /\.(?:js|css)(?:[?#]|$)/i.test(reference));

if (!references.some((reference) => /\.js(?:[?#]|$)/i.test(reference))) {
  throw new Error('dist/index.html does not reference a JavaScript bundle');
}
if (!references.some((reference) => /\.css(?:[?#]|$)/i.test(reference))) {
  throw new Error('dist/index.html does not reference a CSS bundle');
}

for (const reference of references) {
  if (!reference.startsWith('/assets/')) {
    throw new Error(`Unexpected frontend asset URL: ${reference}`);
  }

  const assetPath = resolve(distDirectory, `.${reference.split(/[?#]/, 1)[0]}`);
  const relativePath = relative(distDirectory, assetPath);
  if (relativePath.startsWith(`..${sep}`) || relativePath === '..') {
    throw new Error(`Asset URL resolves outside dist/: ${reference}`);
  }
  if (!statSync(assetPath).isFile()) {
    throw new Error(`Asset URL does not point to a file: ${reference}`);
  }
  console.log(`${reference} -> exists`);
}

const expectedIndexablePaths = [
  '/',
  ...SEO_LANDING_PAGES.map(({ path }) => path),
  '/membership',
  '/registration',
  '/contact',
  '/faq',
];
const sitemap = readFileSync(resolve(distDirectory, 'sitemap.xml'), 'utf8');
const sitemapPaths = [...sitemap.matchAll(/<loc>https:\/\/keralakkaramatrimony\.com([^<]*)<\/loc>/g)]
  .map(([, path]) => path || '/');
if (new Set(sitemapPaths).size !== sitemapPaths.length) {
  throw new Error('sitemap.xml contains duplicate URLs');
}
if (expectedIndexablePaths.some((path) => !sitemapPaths.includes(path))) {
  throw new Error('sitemap.xml is missing an expected public indexable route');
}
if (sitemapPaths.some((path) => !expectedIndexablePaths.includes(path))) {
  throw new Error('sitemap.xml contains a route that is not configured as public and indexable');
}

const escapeHtml = (value) => String(value)
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;');

const homepage = readFileSync(resolve(distDirectory, 'index.html'), 'utf8');
if (!homepage.includes(`<title>${escapeHtml(SEO_PAGES['/'].title)}</title>`)) {
  throw new Error('Homepage SEO title does not match the configured title');
}
if (!homepage.includes(SEO_PAGES['/'].description)) {
  throw new Error('Homepage SEO description is missing');
}
if (!homepage.includes('https://keralakkaramatrimony.com/assets/images/og-banner.jpg')) {
  throw new Error('Homepage social sharing image is missing');
}
if (!homepage.includes('"@type":"Organization"') || !homepage.includes('"@type":"WebSite"')) {
  throw new Error('Homepage Organization and WebSite JSON-LD are missing');
}

for (const page of SEO_LANDING_PAGES) {
  const pageHtml = readFileSync(resolve(distDirectory, page.slug, 'index.html'), 'utf8');
  if (!pageHtml.includes(`<title>${escapeHtml(page.title)}</title>`)) {
    throw new Error(`Missing page-specific title for ${page.path}`);
  }
  if (!pageHtml.includes(`href="https://keralakkaramatrimony.com${page.path}"`)) {
    throw new Error(`Missing canonical URL for ${page.path}`);
  }
  if (!pageHtml.includes(`<h1>${escapeHtml(page.heading)}</h1>`) || !pageHtml.includes(escapeHtml(page.focus))) {
    throw new Error(`Pre-rendered content is incomplete for ${page.path}`);
  }
}

const robots = readFileSync(resolve(distDirectory, 'robots.txt'), 'utf8');
if (!robots.includes('Sitemap: https://keralakkaramatrimony.com/sitemap.xml')) {
  throw new Error('robots.txt does not reference the canonical sitemap');
}
for (const privateRoute of ['/admin0005/', '/api/', '/dashboard/', '/search-matches/']) {
  if (!robots.includes(`Disallow: ${privateRoute}`)) {
    throw new Error(`robots.txt is missing private route disallow rule ${privateRoute}`);
  }
}

console.log('SEO metadata, sitemap, robots, and landing-page prerender checks passed');
