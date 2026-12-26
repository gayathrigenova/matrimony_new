import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { getSeoPage, ORGANIZATION_SCHEMA, SITE_NAME, SITE_URL, SOCIAL_IMAGE } from "../data/seoConfig";

function setMeta(attribute, key, content) {
  let element = document.head.querySelector(`meta[${attribute}="${key}"]`);
  if (!element) {
    element = document.createElement("meta");
    element.setAttribute(attribute, key);
    document.head.appendChild(element);
  }
  element.setAttribute("content", content);
}

export default function SeoManager() {
  const { pathname } = useLocation();

  useEffect(() => {
    const canonicalPath = pathname === "/" ? "/" : pathname.replace(/\/+$/, "");
    const page = getSeoPage(canonicalPath);
    const canonical = `${SITE_URL}${canonicalPath}`;
    const robots = page.indexable ? "index, follow, max-image-preview:large" : "noindex, nofollow";

    document.title = page.title;
    setMeta("name", "description", page.description);
    setMeta("name", "robots", robots);
    setMeta("name", "author", SITE_NAME);
    const verificationToken = import.meta.env.VITE_GOOGLE_SITE_VERIFICATION;
    if (verificationToken) setMeta("name", "google-site-verification", verificationToken);
    setMeta("property", "og:type", "website");
    setMeta("property", "og:site_name", SITE_NAME);
    setMeta("property", "og:title", page.title);
    setMeta("property", "og:description", page.description);
    setMeta("property", "og:url", canonical);
    setMeta("property", "og:image", SOCIAL_IMAGE);
    setMeta("property", "og:image:width", "1200");
    setMeta("property", "og:image:height", "630");
    setMeta("property", "og:locale", "en_IN");
    setMeta("name", "twitter:card", "summary_large_image");
    setMeta("name", "twitter:title", page.title);
    setMeta("name", "twitter:description", page.description);
    setMeta("name", "twitter:image", SOCIAL_IMAGE);

    let canonicalElement = document.head.querySelector('link[rel="canonical"]');
    if (!canonicalElement) {
      canonicalElement = document.createElement("link");
      canonicalElement.rel = "canonical";
      document.head.appendChild(canonicalElement);
    }
    canonicalElement.href = canonical;

    let schemaElement = document.getElementById("site-structured-data");
    if (pathname === "/") {
      if (!schemaElement) {
        schemaElement = document.createElement("script");
        schemaElement.id = "site-structured-data";
        schemaElement.type = "application/ld+json";
        document.head.appendChild(schemaElement);
      }
      schemaElement.textContent = JSON.stringify(ORGANIZATION_SCHEMA);
    } else {
      schemaElement?.remove();
    }
  }, [pathname]);

  return null;
}
