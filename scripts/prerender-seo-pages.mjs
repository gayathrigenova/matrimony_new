import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SEO_LANDING_PAGES } from "../src/data/seoLandingPages.js";
import { SEO_PAGES } from "../src/data/seoConfig.js";

const projectRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const distDirectory = resolve(projectRoot, "dist");
const indexPath = resolve(distDirectory, "index.html");
const baseHtml = readFileSync(indexPath, "utf8");
const siteUrl = "https://keralakkaramatrimony.com";
const siteName = "Keralakkara Matrimony";
const socialImage = `${siteUrl}/assets/images/og-banner.jpg`;

writeFileSync(resolve(distDirectory, "seo-manifest.json"), JSON.stringify({
  pages: SEO_PAGES,
  landingPages: SEO_LANDING_PAGES,
}, null, 2), "utf8");

const indexablePaths = [
  ...Object.entries(SEO_PAGES).filter(([, page]) => page.indexable).map(([path]) => path),
  ...SEO_LANDING_PAGES.map(({ path }) => path),
];
const sitemapXml = [
  '<?xml version="1.0" encoding="UTF-8"?>',
  '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
  ...indexablePaths.map((path) => `  <url><loc>${siteUrl}${path}</loc></url>`),
  '</urlset>',
  '',
].join("\n");
writeFileSync(resolve(distDirectory, "sitemap.xml"), sitemapXml, "utf8");

const escapeHtml = (value) => String(value)
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&#39;");

function setMeta(html, attribute, key, content) {
  const escapedKey = key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const matcher = new RegExp(`<meta\\s+${attribute}=["']${escapedKey}["'][^>]*\\/?\\s*>`, "i");
  const tag = `<meta ${attribute}="${escapeHtml(key)}" content="${escapeHtml(content)}" />`;
  return matcher.test(html) ? html.replace(matcher, tag) : html.replace("</head>", `    ${tag}\n  </head>`);
}

function setCanonical(html, canonical) {
  const matcher = /<link\s+rel=["']canonical["'][^>]*\/?\s*>/i;
  const tag = `<link rel="canonical" href="${escapeHtml(canonical)}" />`;
  return matcher.test(html) ? html.replace(matcher, tag) : html.replace("</head>", `    ${tag}\n  </head>`);
}

function buildPage(page) {
  const canonical = `${siteUrl}${page.path}`;
  let html = baseHtml.replace(/<title>[\s\S]*?<\/title>/i, `<title>${escapeHtml(page.title)}</title>`);
  html = setMeta(html, "name", "description", page.description);
  html = setMeta(html, "name", "robots", "index, follow, max-image-preview:large");
  html = setMeta(html, "name", "author", siteName);
  html = setMeta(html, "property", "og:type", "website");
  html = setMeta(html, "property", "og:site_name", siteName);
  html = setMeta(html, "property", "og:title", page.title);
  html = setMeta(html, "property", "og:description", page.description);
  html = setMeta(html, "property", "og:url", canonical);
  html = setMeta(html, "property", "og:image", socialImage);
  html = setMeta(html, "property", "og:image:width", "1200");
  html = setMeta(html, "property", "og:image:height", "630");
  html = setMeta(html, "property", "og:locale", "en_IN");
  html = setMeta(html, "name", "twitter:card", "summary_large_image");
  html = setMeta(html, "name", "twitter:title", page.title);
  html = setMeta(html, "name", "twitter:description", page.description);
  html = setMeta(html, "name", "twitter:image", socialImage);
  html = setCanonical(html, canonical);
  html = html.replace(/<script\s+id=["']site-structured-data["'][\s\S]*?<\/script>/i, "");

  const body = `<article class="seo-landing-page"><header class="seo-landing-header"><h1>${escapeHtml(page.heading)}</h1><p>${escapeHtml(page.intro)}</p></header><section aria-labelledby="seo-landing-about"><h2 id="seo-landing-about">Finding a suitable match</h2><p>${escapeHtml(page.details)}</p></section><section aria-labelledby="seo-landing-who"><h2 id="seo-landing-who">A search shaped around your priorities</h2><p>${escapeHtml(page.usefulFor)}</p></section><section aria-labelledby="seo-landing-planning"><h2 id="seo-landing-planning">Planning your search</h2><p>${escapeHtml(page.focus)}</p></section><nav class="seo-landing-actions" aria-label="Matrimony next steps"><a href="/registration">Create a profile</a><a href="/search">Explore matrimony search</a></nav></article>`;
  return html.replace('<div id="root"></div>', `<div id="root">${body}</div>`);
}

for (const page of SEO_LANDING_PAGES) {
  const outputPath = resolve(distDirectory, page.slug, "index.html");
  mkdirSync(dirname(outputPath), { recursive: true });
  writeFileSync(outputPath, buildPage(page), "utf8");
  console.log(`Pre-rendered ${page.path}`);
}
