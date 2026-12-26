import { useEffect } from "react";
import { useLocation } from "react-router-dom";

const MEASUREMENT_ID = import.meta.env.VITE_GA4_MEASUREMENT_ID;

function analyticsPath(pathname) {
  return (pathname || "/")
    .replace(/^\/profiles\/[^/]+/, "/profiles/:id")
    .replace(/^\/search-matches\/[^/]+/, "/search-matches/:id")
    .replace(/^\/reset-password\/[^/]+\/[^/]+/, "/reset-password/:uid/:token")
    .replace(/^\/admin0005\/(view|edit)\/[^/]+/, "/admin0005/$1/:id");
}

function loadAnalytics() {
  if (!MEASUREMENT_ID || window.gtag) return;

  window.dataLayer = window.dataLayer || [];
  window.gtag = (...args) => window.dataLayer.push(args);
  window.gtag("js", new Date());
  window.gtag("config", MEASUREMENT_ID, {
    send_page_view: false,
    anonymize_ip: true,
    allow_google_signals: false,
    allow_ad_personalization_signals: false,
  });

  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(MEASUREMENT_ID)}`;
  document.head.appendChild(script);
}

export default function AnalyticsManager() {
  const { pathname } = useLocation();

  useEffect(() => {
    const trackIfConsented = () => {
      if (!MEASUREMENT_ID || window.localStorage.getItem("analytics-consent") !== "granted") return;
      loadAnalytics();
      window.gtag("event", "page_view", { page_path: analyticsPath(pathname) });
    };

    trackIfConsented();
    window.addEventListener("analytics-consent-change", trackIfConsented);
    return () => window.removeEventListener("analytics-consent-change", trackIfConsented);
  }, [pathname]);

  return null;
}
