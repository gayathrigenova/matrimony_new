import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Mail,
  Phone,
  MessageCircleMore,
  IdCard,
  Briefcase,
  UsersRound,
  MapPin,
  Heart,
  Sparkles,
} from "lucide-react";

import { TERMS_TEXT, PRIVACY_TEXT } from "../data/legalTexts";
import DefaultAvatar from "../components/DefaultAvatar";
import ProtectedImage from "../components/ProtectedImage";
import WatermarkedProfilePhoto from "../components/WatermarkedProfilePhoto";
import PremiumBadge from "../components/PremiumBadge";
import './Home.css';
import homeBannerImage from "../assets/Slider.webp";
import {
  API_URL,
  fetchWithTokenRefresh,
  hasAuthenticatedSession,
  readApiResponse,
} from "../api.js";
import { useContentProtection } from "../hooks/useContentProtection";
import { sanitizeDigits } from "../utils/numericInput.js";

export default function Home() {
  const [lookingFor, setLookingFor] = useState('female');
  const [activeFilter, setActiveFilter] = useState('all');
  const [profiles, setProfiles] = useState([]);
  const [profilesLoading, setProfilesLoading] = useState(true);
  const [profilesError, setProfilesError] = useState("");
  const [isAuthenticated, setIsAuthenticated] = useState(hasAuthenticatedSession);
  const navigate = useNavigate();

  useContentProtection({ enabled: true });

  useEffect(() => {
    let active = true;
    let requestController;

    const fetchProfiles = async () => {
      requestController?.abort();
      const currentController = new AbortController();
      requestController = currentController;

      try {
        const response = await fetchWithTokenRefresh(`${API_URL}/registrations/featured/`, {
          cache: "no-store",
          signal: currentController.signal,
        });
        const data = await readApiResponse(response);
        if (!response.ok) {
          throw new Error(data.detail || "Unable to load profiles.");
        }

        const results = Array.isArray(data) ? data : data.results;
        if (!Array.isArray(results)) {
          throw new Error("The profiles response was invalid.");
        }

        if (active) {
          setProfiles(results);
          setProfilesError("");
        }
      } catch (error) {
        if (active && error.name !== "AbortError") {
          setProfilesError(error.message || "Unable to load profiles.");
        }
      } finally {
        if (active && requestController === currentController) {
          requestController = null;
          setProfilesLoading(false);
        }
      }
    };

    fetchProfiles();
    const refreshAfterAuthChange = () => fetchProfiles();
    const refreshTimer = window.setInterval(fetchProfiles, 60_000);
    const refreshWhenVisible = () => {
      if (document.visibilityState === "visible") fetchProfiles();
    };
    document.addEventListener("visibilitychange", refreshWhenVisible);
    window.addEventListener("auth-change", refreshAfterAuthChange);
    window.addEventListener("storage", refreshAfterAuthChange);

    return () => {
      active = false;
      window.clearInterval(refreshTimer);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      window.removeEventListener("auth-change", refreshAfterAuthChange);
      window.removeEventListener("storage", refreshAfterAuthChange);
      requestController?.abort();
    };
  }, []);

  useEffect(() => {
    const refreshAuthStatus = () => {
      setIsAuthenticated(hasAuthenticatedSession());
    };
    window.addEventListener('auth-change', refreshAuthStatus);
    window.addEventListener('storage', refreshAuthStatus);
    return () => {
      window.removeEventListener('auth-change', refreshAuthStatus);
      window.removeEventListener('storage', refreshAuthStatus);
    };
  }, []);

  const [formData, setFormData] = useState({
    name: '',
    phone: '',
  });
  const [phoneError, setPhoneError] = useState("");
  const [checkingPhone, setCheckingPhone] = useState(false);
  const [legalModal, setLegalModal] = useState(null);
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') setLegalModal(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const handleFormChange = (e) => {
    const value = e.target.name === "phone"
      ? sanitizeDigits(e.target.value, 10)
      : e.target.value;
    setFormData({ ...formData, [e.target.name]: value });
    if (e.target.name === "phone") setPhoneError("");
  };

  const handleRegisterSubmit = async (e) => {
    e.preventDefault();
    setPhoneError("");
    const phoneDigits = sanitizeDigits(formData.phone, 10);
    if (!/^[0-9]{10}$/.test(phoneDigits)) {
      setPhoneError("Enter a valid 10-digit mobile number.");
      return;
    }
    setCheckingPhone(true);
    try {
      const response = await fetch(`${API_URL}/registrations/availability/`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: formData.phone }),
      });
      const result = await readApiResponse(response);
      if (!response.ok) throw new Error(result.detail || "Could not verify this number. Please try again.");
      if (result.errors?.phone) { setPhoneError(result.errors.phone); return; }
    } catch (error) {
      setPhoneError(error.message || "Could not verify this number. Please try again.");
      return;
    } finally { setCheckingPhone(false); }
    navigate('/registration', {
      state: {
        name: formData.name,
        phone: formData.phone,
        gender: lookingFor === 'male' ? 'Male' : 'Female',
      }
    });
  };

  const visibleProfiles = profiles.filter((profile) =>
    (isAuthenticated || activeFilter === 'all' || profile.gender?.toLowerCase() === activeFilter)
  ).sort((a, b) => {
    const diamondPriority = Number(b.membership_tier === "diamond") - Number(a.membership_tier === "diamond");
    return diamondPriority || Number(Boolean(b.is_highlighted)) - Number(Boolean(a.is_highlighted));
  });

  return (
    <div className="home-page-content">
      <div className="home-background-effect" aria-hidden="true" />
      <div className="home-hero">
        <img className="home-hero-image" src={homeBannerImage} alt="Krishnan and Radha illustration on the Keralakkara Matrimony banner" fetchPriority="high" />
        <div className="hero-overlay"></div>
        <div className={isAuthenticated ? "hero-content-wrapper authenticated" : "hero-content-wrapper"}>
          <div className="hero-text-side">
            <p className="hero-community-kicker">A matrimonial platform for Kerala and beyond</p>
            <div className="hero-community-badge">
              <strong>Ezhava &amp; Thiyya</strong>
              <span>Matrimony</span>
            </div>
            <h1>Ezhava &amp; Thiyya Matrimony</h1>
            <h2 className="hero-supporting-heading">Find Your Perfect Life Partner</h2>
            <p className="hero-community-description">
              A matrimonial platform dedicated to Ezhava and Thiyya communities across Kerala and beyond.
            </p>
          </div>
          {!isAuthenticated && <div className="hero-form-card">
            <div className="hero-form-header">
              <div className="hero-form-heading-icon"><UsersRound size={18} aria-hidden="true" /></div>
              <div>
                <h3>Register Free</h3>
                <p>Create your profile and start your search for the perfect match</p>
              </div>
            </div>
            <form onSubmit={handleRegisterSubmit}>
              <div className="hero-form-row">
                <label className="hero-select-wrapper hero-looking-for-wrapper">
                  <span>Looking for</span>
                  <select value={lookingFor} onChange={(event) => setLookingFor(event.target.value)}>
                    <option value="female">Female</option>
                    <option value="male">Male</option>
                  </select>
                </label>
              </div>
              {phoneError && <p className="registration-field-error" role="alert">{phoneError}</p>}

              <div className="hero-form-row">
                <div className="hero-input-wrapper">
                  <input type="text" name="name" placeholder="Enter your name" value={formData.name} onChange={handleFormChange} required />
                </div>
              </div>

              <div className="hero-form-row">
                <div className="phone-input-group">
                  <span className="country-code">🇮🇳 +91</span>
                  <input
                    type="tel"
                    inputMode="numeric"
                    pattern="[0-9]{10}"
                    maxLength={10}
                    name="phone"
                    placeholder="Enter mobile number"
                    value={formData.phone}
                    onChange={handleFormChange}
                    required
                  />
                </div>
              </div>

              <div className="terms-row">
                <input type="checkbox" id="homeAcceptTerms" required />
                <span>
                  <label htmlFor="homeAcceptTerms">I agree to the </label>
                  <button type="button" className="hero-legal-link" onClick={() => setLegalModal('terms')}>
                    Terms &amp; Conditions
                  </button>
                  {" "}and{" "}
                  <button type="button" className="hero-legal-link" onClick={() => setLegalModal('privacy')}>
                    Privacy Policy
                  </button>
                  .
                </span>
              </div>

              <button type="submit" className="hero-register-btn" disabled={checkingPhone}>
                {checkingPhone ? "Checking..." : "Register Free"}
              </button>
            </form>
          </div>}
        </div>
      </div>

      <div className="section-container">
        <div className="featured-section-header">
          <div className="featured-section-heading">
            <h2 className="section-title1"><Heart size={22} fill="currentColor" aria-hidden="true" />Featured Matches</h2>
            <p className="section-subtitle">Profiles to explore</p>
          </div>
          {!isAuthenticated && <div className="featured-filter-tabs" aria-label="Filter featured matches">
            <button className={`filter-tab ${activeFilter === 'all' ? 'active' : ''}`} onClick={() => setActiveFilter('all')}>All</button>
            <button className={`filter-tab ${activeFilter === 'female' ? 'active' : ''}`} onClick={() => setActiveFilter('female')}>Female</button>
            <button className={`filter-tab ${activeFilter === 'male' ? 'active' : ''}`} onClick={() => setActiveFilter('male')}>Male</button>
          </div>}
        </div>

        {profilesLoading && <p className="section-subtitle" role="status">Loading profiles...</p>}
        {profilesError && <p className="section-subtitle" role="alert">{profilesError}</p>}
        {!profilesLoading && !profilesError && visibleProfiles.length === 0 && (
          <p className="section-subtitle" role="status">No profiles available at the moment.</p>
        )}

        <div className="profiles-grid" data-nosnippet>
          {visibleProfiles.map((profile) => {
            const occupation = profile.occupation || profile.occupation_level;
            const location = [profile.district || profile.place || profile.city, profile.state]
              .filter(Boolean)
              .join(", ");
            const hasBirthStarField = Object.prototype.hasOwnProperty.call(profile, "birth_star");
            const birthStar = hasBirthStarField ? profile.birth_star : null;

            return (
              <Link
                key={profile.id}
                className={`profile-card${profile.is_highlighted ? " profile-card--highlighted" : ""}`}
                to={`/profiles/${profile.id}`}
                state={{ from: "/", backLabel: "Home" }}
                aria-label={`View ${profile.full_name}'s profile`}
              >
                <FeaturedProfilePhoto
                  url={profile.blurred_photo_url}
                  name={profile.full_name}
                  gender={profile.gender}
                  isAuthenticated={isAuthenticated}
                />
                <span className="home-card-featured">Featured</span>
                <span className="home-card-heart" aria-hidden="true"><Heart size={17} /></span>
                <div className="profile-info">
                  <div className="home-profile-name-line">
                    <h3 className="home-profile-name">
                      <span className="diamond-badge-name">{profile.full_name || "Profile"}</span>
                    </h3>
                    {profile.has_premium_badge ? <PremiumBadge /> : null}
                  </div>
                  <div className="home-profile-id">
                    <IdCard size={14} aria-hidden="true" />
                    <span>{profile.matrimony_id || "Not assigned"}</span>
                    {profile.age != null && (
                      <span className="featured-card-age">{profile.age} Years</span>
                    )}
                  </div>
                  <div className="home-profile-details">
                    <div className="home-profile-primary-line">
                      <span className="home-profile-detail home-profile-birth-star" title={birthStar || (hasBirthStarField ? "Birth Star not specified" : "Birth Star unavailable")}>
                        <Sparkles size={14} aria-hidden="true" />
                        <span>{birthStar || (hasBirthStarField ? "Not specified" : "Birth Star unavailable")}</span>
                      </span>
                      {occupation && (
                        <>
                          <span className="home-profile-detail-divider" aria-hidden="true">|</span>
                          <span className="home-profile-detail home-profile-occupation" title={occupation}>
                            <Briefcase size={14} aria-hidden="true" />
                            <span>{occupation}</span>
                          </span>
                        </>
                      )}
                    </div>
                    <span className="home-profile-detail home-profile-location-line" title={location || "Location not specified"}>
                        <MapPin size={14} aria-hidden="true" />
                        <span>{location || "Location not specified"}</span>
                    </span>
                  </div>
                  <div className="home-profile-actions">
                    <span className="home-view-profile-btn">
                      View Profile
                    </span>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      </div>

      <section className="home-seo-intro" aria-labelledby="home-seo-heading">
        <h2 id="home-seo-heading">Welcome to Keralakkara Matrimony</h2>
        <p>
          Keralakkara Matrimony is a matrimonial platform for the Ezhava and Thiyya communities in Kerala. Individuals and families can consider preferences, values, and traditions as they look for a compatible life partner.
        </p>
        <p>
          Explore matrimony options connected with Kozhikode, Kannur, Malappuram, Kasaragod, Thrissur, Ernakulam, Palakkad, and other districts across Kerala. Whether you are looking for Ezhava brides and grooms or Thiyya brides and grooms, create a profile and begin your search. People may also search for Tiyya, Ezava, or Thiyya Ezhava matrimony, or describe their search as an Ezhava marriage bureau or Thiyya marriage bureau.
        </p>
        <p lang="ml">
          ഈഴവ മാട്രിമോണി, തിയ്യ മാട്രിമോണി, തീയ്യ മാട്രിമോണി, ഈഴവ വിവാഹം, തിയ്യ വിവാഹം എന്നിവ തേടുന്നവർക്ക് കേരളക്കര മാട്രിമോണിയിൽ പ്രൊഫൈൽ സൃഷ്ടിച്ച് വിവാഹ ആലോചനകൾ ആരംഭിക്കാം. ഈഴവ വിവാഹ ആലോചനകൾക്കും തിയ്യ വിവാഹ ആലോചനകൾക്കും സൗജന്യ വിവാഹ രജിസ്ട്രേഷൻ വഴി തുടക്കം കുറിക്കാം.
        </p>
        <Link to="/registration">Register free and get started</Link>
      </section>

      <div className="features-section">
        <h2 className="section-title1" style={{ marginBottom: '1rem', textAlign: 'center' }}>Why Choose Keralakkara Matrimony?</h2>
        <p className="section-subtitle">Explore profiles and use your preferences to guide your search.</p>
        
        <div className="features-grid">
          <div className="feature-box">
            <h3>Profile Details</h3>
            <p>Add the details that help prospective matches understand your background and preferences.</p>
          </div>
          <div className="feature-box">
            <h3>Profile Privacy</h3>
            <p>Review the privacy settings available for your profile and account information.</p>
          </div>
          <div className="feature-box">
            <h3>Search Preferences</h3>
            <p>Use the available search options to explore profiles according to the preferences you choose.</p>
          </div>
        </div>
      </div>
      
      <div className="support-section">
        <div className="support-item">
          <Mail size={22} />
          <div>
            <h4>Support Request</h4>
            <a href="mailto:support@keralakkaramatrimony.com">
              support@keralakkaramatrimony.com
            </a>
          </div>
        </div>

        <div className="support-item">
          <Phone size={22} />
          <div>
            <h4>Call Us</h4>
            <a href="tel:+917559080005">+91 755 908 0005</a>
          </div>
        </div>

        <div className="support-item">
          <MessageCircleMore size={22} />
          <div>
            <h4>WhatsApp</h4>
            <a
              href="https://wa.me/917559080005"
              target="_blank"
              rel="noreferrer"
            >
              +91 755 908 0005
            </a>
          </div>
        </div>
      </div>

      {legalModal && (
        <div className="hero-legal-backdrop" onClick={() => setLegalModal(null)}>
          <div className="hero-legal-modal" onClick={(e) => e.stopPropagation()}>
            <div className="hero-legal-header">
              <h2>{legalModal === 'terms' ? "Terms of Use – Keralakkara Matrimony" : "Privacy Policy – Keralakkara Matrimony"}</h2>
              <span className="hero-legal-updated">Last Updated: January 1, 2025</span>
              <button className="hero-legal-close" onClick={() => setLegalModal(null)} aria-label="Close">&times;</button>
            </div>
            <div className="hero-legal-content">
              <pre>{legalModal === 'terms' ? TERMS_TEXT : PRIVACY_TEXT}</pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function FeaturedProfilePhoto({ url, name, gender, isAuthenticated }) {
  const [failedUrl, setFailedUrl] = useState("");
  const photoUrl = url && isAuthenticated
    ? `${url}${url.includes("?") ? "&" : "?"}unblurred=1`
    : url;

  if (!url || failedUrl === photoUrl) {
    return (
      <DefaultAvatar
        className="profile-img profile-img-placeholder"
        size={96}
        gender={gender}
      />
    );
  }

  if (isAuthenticated) {
    return (
      <div className="featured-profile-photo-frame">
        <ProtectedImage
          src={photoUrl}
          alt={name || "Profile photo"}
          className="profile-img"
          fallback={(
            <DefaultAvatar
              className="profile-img profile-img-placeholder"
              size={96}
              gender={gender}
            />
          )}
          watermark
        />
      </div>
    );
  }

  return (
    <WatermarkedProfilePhoto>
      <img
        src={photoUrl}
        alt={name || "Profile photo"}
        loading="lazy"
        decoding="async"
        className="profile-img"
        onError={() => setFailedUrl(photoUrl)}
      />
    </WatermarkedProfilePhoto>
  );
}
