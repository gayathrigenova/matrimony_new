import { SEO_LANDING_BY_PATH } from "./seoLandingPages.js";

export const SITE_URL = "https://keralakkaramatrimony.com";
export const SITE_NAME = "Keralakkara Matrimony";
export const SOCIAL_IMAGE = `${SITE_URL}/assets/images/og-banner.jpg`;
export const LOGO_IMAGE = `${SITE_URL}/assets/images/logo.png`;

const page = (title, description, indexable = true) => ({ title, description, indexable });

export const SEO_PAGES = {
  "/": page(
    "Ezhava & Thiyya Matrimony Kerala | Keralakkara Matrimony",
    "Find your ideal life partner on Keralakkara Matrimony, a Kerala matrimonial platform for Ezhava and Thiyya communities. Register free and explore matches.",
  ),
  "/search": page(
    "Search Ezhava & Thiyya Brides and Grooms | Keralakkara Matrimony",
    "Explore matrimonial profiles and search preferences for Ezhava and Thiyya brides and grooms in Kerala.",
    false,
  ),
  "/membership": page(
    "Ezhava & Thiyya Matrimony Membership Plans | Keralakkara Matrimony",
    "Review membership options for your Ezhava or Thiyya matrimony profile on Keralakkara Matrimony.",
  ),
  "/registration": page(
    "Free Ezhava & Thiyya Matrimony Registration | Keralakkara Matrimony",
    "Create an Ezhava or Thiyya matrimony profile on Keralakkara Matrimony and begin exploring matches.",
  ),
  "/login": page(
    "Member Login | Keralakkara Matrimony",
    "Sign in to your Keralakkara Matrimony account.",
    false,
  ),
  "/contact": page(
    "Contact Keralakkara Matrimony Kerala",
    "Contact Keralakkara Matrimony for help with your account, registration, or membership.",
  ),
  "/faq": page(
    "Frequently Asked Questions | Keralakkara Matrimony",
    "Find answers to common questions about Keralakkara Matrimony, registration, profiles, and membership.",
  ),
  "/registration-details": page("Complete Your Matrimony Profile | Keralakkara Matrimony", "Continue setting up your Keralakkara Matrimony profile.", false),
  "/registration-details3": page("Complete Your Matrimony Profile | Keralakkara Matrimony", "Continue setting up your Keralakkara Matrimony profile.", false),
  "/forgot-password": page("Reset Your Password | Keralakkara Matrimony", "Request a password reset for your Keralakkara Matrimony account.", false),
  "/reset-password": page("Reset Your Password | Keralakkara Matrimony", "Set a new password for your Keralakkara Matrimony account.", false),
  "/404": page("Page Not Found | Keralakkara Matrimony", "The requested page could not be found on Keralakkara Matrimony.", false),
};

export const ORGANIZATION_SCHEMA = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": `${SITE_URL}/#organization`,
      name: SITE_NAME,
      url: `${SITE_URL}/`,
      logo: LOGO_IMAGE,
      description: "A matrimonial platform for Ezhava and Thiyya communities in Kerala.",
      areaServed: { "@type": "State", name: "Kerala" },
    },
    {
      "@type": "WebSite",
      "@id": `${SITE_URL}/#website`,
      name: SITE_NAME,
      url: `${SITE_URL}/`,
      inLanguage: "en-IN",
      publisher: { "@id": `${SITE_URL}/#organization` },
    },
  ],
};

export function getSeoPage(pathname) {
  const normalizedPath = pathname === "/" ? "/" : pathname.replace(/\/+$/, "");
  const landingPage = SEO_LANDING_BY_PATH[normalizedPath];
  if (landingPage) return page(landingPage.title, landingPage.description);
  if (normalizedPath.startsWith("/profiles/")) {
    return page("Matrimony Profile | Keralakkara Matrimony", "View a matrimonial profile on Keralakkara Matrimony.", false);
  }
  if (normalizedPath.startsWith("/search-matches")) {
    return page("Private Match Search | Keralakkara Matrimony", "Search matches in your Keralakkara Matrimony account.", false);
  }
  if (normalizedPath.startsWith("/admin") || ["/dashboard", "/profile", "/interests", "/shortlist", "/settings", "/messages", "/photos"].some((route) => normalizedPath === route || normalizedPath.startsWith(`${route}/`))) {
    return page("Member Account | Keralakkara Matrimony", "Manage your Keralakkara Matrimony account.", false);
  }
  if (normalizedPath.startsWith("/reset-password/")) return SEO_PAGES["/reset-password"];
  return SEO_PAGES[normalizedPath] || SEO_PAGES["/404"];
}
