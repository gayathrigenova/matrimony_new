import { Link, useLocation } from "react-router-dom";
import { SEO_LANDING_BY_PATH } from "../data/seoLandingPages";
import "./SeoLandingPage.css";

export default function SeoLandingPage() {
  const { pathname } = useLocation();
  const page = SEO_LANDING_BY_PATH[pathname === "/" ? "/" : pathname.replace(/\/+$/, "")];
  if (!page) return null;

  return (
    <article className="seo-landing-page">
      <header className="seo-landing-header">
        <h1>{page.heading}</h1>
        <p>{page.intro}</p>
      </header>
      <section aria-labelledby="seo-landing-about">
        <h2 id="seo-landing-about">Finding a suitable match</h2>
        <p>{page.details}</p>
      </section>
      <section aria-labelledby="seo-landing-who">
        <h2 id="seo-landing-who">A search shaped around your priorities</h2>
        <p>{page.usefulFor}</p>
      </section>
      <section aria-labelledby="seo-landing-planning">
        <h2 id="seo-landing-planning">Planning your search</h2>
        <p>{page.focus}</p>
      </section>
      <nav className="seo-landing-actions" aria-label="Matrimony next steps">
        <Link to="/registration">Create a profile</Link>
        <Link to="/search">Explore matrimony search</Link>
      </nav>
    </article>
  );
}
