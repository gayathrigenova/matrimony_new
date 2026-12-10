import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import ProtectedImage from "./ProtectedImage";
import "./PremiumProfileInfo.css";

const contactLabels = {
  email: "Email",
  phone: "Phone",
  alternate_phone: "Alternate phone",
  contact_name: "Contact person",
  relationship: "Relationship",
  contact_phone: "Contact person's phone",
  country_code: "Country code",
  extra_phone: "Additional phone",
};

export default function PremiumProfileInfo({ profileId, profile = null }) {
  const token = localStorage.getItem("access_token");
  const [contactsRemaining, setContactsRemaining] = useState(null);
  const [horoscopeAccess, setHoroscopeAccess] = useState(Boolean(profile?.horoscope_url));
  const [showHoroscope, setShowHoroscope] = useState(false);
  const [contact, setContact] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [membershipStatusError, setMembershipStatusError] = useState("");

  useEffect(() => {
    if (!token || !profileId) return;

    let active = true;
    let membershipChanged = false;
    const handleMembershipChange = (event) => {
      if (!event?.detail) return;
      membershipChanged = true;
      setContactsRemaining(event.detail.contacts_remaining);
      setHoroscopeAccess(Boolean(event.detail.horoscope_access || profile?.horoscope_url));
      setMembershipStatusError("");
    };
    window.addEventListener("membership-change", handleMembershipChange);

    fetchWithTokenRefresh(`${API_URL}/memberships/status/`)
      .then(async (response) => {
        const data = await readApiResponse(response);
        if (!response.ok) {
          throw new Error(data.detail || "Unable to load membership details.");
        }
        if (active && !membershipChanged) {
          setContactsRemaining(data.contacts_remaining);
          setHoroscopeAccess(Boolean(data.horoscope_access || profile?.horoscope_url));
          setMembershipStatusError("");
        }
      })
      .catch((requestError) => {
        if (active) {
          setMembershipStatusError(requestError.message || "Unable to load membership details.");
        }
      });

    return () => {
      active = false;
      window.removeEventListener("membership-change", handleMembershipChange);
    };
  }, [profileId, token, profile?.horoscope_url]);

  const handleViewContact = async () => {
    setLoading(true);
    setError("");

    try {
      const response = await fetchWithTokenRefresh(
        `${API_URL}/memberships/contacts/${profileId}/unlock/`,
        { method: "POST" },
      );
      const data = await readApiResponse(response);
      if (!response.ok) {
        if (response.status === 402) setContactsRemaining(0);
        throw new Error(data.detail || "Unable to view contact details.");
      }

      setContact(data.contact);
      setContactsRemaining(data.contacts_remaining);
    } catch (requestError) {
      setError(requestError.message || "Unable to view contact details.");
    } finally {
      setLoading(false);
    }
  };

  const contactValues = contact
    ? Object.entries(contact).filter(([, value]) => value !== null && value !== undefined && String(value).trim())
    : [];

  const canViewHoroscope = Boolean(token && (horoscopeAccess || profile?.horoscope_url));
  const horoscopeAvailable = profile ? Boolean(profile.horoscope_available) : true;
  const horoscopeSrc = profile?.horoscope_url || `${API_URL}/memberships/profiles/${profileId}/horoscope/`;

  return (
    <section className="premium-profile-info" aria-label="Premium profile information">
      <div className="premium-profile-info-card">
        <span className="premium-profile-info-label">Contact details</span>
        {contact ? (
          <div className="premium-profile-contact-values">
            {contactValues.map(([key, value]) => (
              <p key={key}>
                <strong>{contactLabels[key] || key}</strong>
                <span>{value}</span>
              </p>
            ))}
            {!contactValues.length ? <span>No contact details available.</span> : null}
          </div>
        ) : (
          <>
            <span className="premium-profile-info-preview" aria-hidden="true">
              Phone and email
            </span>
            {token ? (
              contactsRemaining === 0 ? (
                <Link className="premium-profile-info-cta premium-profile-info-cta--large" to="/membership">
                  No contacts remaining. View membership plans
                </Link>
              ) : (
                <button
                  type="button"
                  className="premium-profile-info-cta premium-profile-info-action"
                  onClick={handleViewContact}
                  disabled={loading}
                >
                  {loading
                    ? "Loading contact…"
                    : `View contact${contactsRemaining === null ? "" : ` · ${contactsRemaining} remaining`}`}
                </button>
              )
            ) : (
              <Link className="premium-profile-info-cta" to="/membership">
                🔒 Upgrade membership to view contact details
              </Link>
            )}
          </>
        )}
        {membershipStatusError ? (
          <span className="premium-profile-info-status" role="status">
            Membership details are temporarily unavailable. Contact access will still be checked securely.
          </span>
        ) : null}
        {error ? <span className="premium-profile-info-error" role="alert">{error}</span> : null}
      </div>

      {canViewHoroscope ? (
        <div className="premium-profile-info-card">
          <span className="premium-profile-info-label">Horoscope</span>
          {!horoscopeAvailable ? (
            <span className="premium-profile-info-muted">
              Horoscope access active · Not uploaded by this member yet.
            </span>
          ) : showHoroscope ? (
            <div className="premium-horoscope-viewer">
              <ProtectedImage
                src={horoscopeSrc}
                alt="Member horoscope"
                className="premium-horoscope-image"
                watermark
                fallback={<span className="premium-profile-info-error" role="status">Horoscope unavailable</span>}
              />
              <button
                type="button"
                className="premium-profile-info-cta premium-profile-info-action"
                onClick={() => setShowHoroscope(false)}
              >
                Hide horoscope
              </button>
            </div>
          ) : (
            <>
              <span className="premium-profile-info-unlocked">Horoscope viewing unlocked</span>
              <button
                type="button"
                className="premium-profile-info-cta premium-profile-info-action"
                onClick={() => setShowHoroscope(true)}
              >
                View horoscope
              </button>
            </>
          )}
        </div>
      ) : (
        <Link
          className="premium-profile-info-card"
          to="/membership"
          aria-label="Upgrade membership to view this horoscope"
        >
          <span className="premium-profile-info-label">Horoscope</span>
          <span className="premium-profile-info-preview" aria-hidden="true">
            Horoscope details
          </span>
          <span className="premium-profile-info-cta premium-profile-info-cta--large">
            🔒 Upgrade membership to view this horoscope
          </span>
        </Link>
      )}
    </section>
  );
}
