import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import WatermarkedProfilePhoto from "../components/WatermarkedProfilePhoto";
import DefaultAvatar from "../components/DefaultAvatar";
import PremiumBadge from "../components/PremiumBadge";
import ProfileInterestActions from "../components/ProfileInterestActions";
import "./Profile.css";
import { useContentProtection } from "../hooks/useContentProtection";

const GENDER_FILTERS = ["All", "Men", "Women"];
const GENDER_MAP = { Men: "Male", Women: "Female" };

export default function Profiles() {
  const [searchParams] = useSearchParams();
  const birthStar = searchParams.get("birth_star") || "";
  const matrimonyId = (searchParams.get("matrimony_id") || "").replace(/\s+/g, "");
  const searchKey = new URLSearchParams({ birthStar, matrimonyId }).toString();
  const [result, setResult] = useState(null);
  const [genderFilter, setGenderFilter] = useState("All");
  const loading = !result || result.key !== searchKey;
  const allProfiles = result?.key === searchKey ? result.profiles : [];
  const profiles = genderFilter === "All"
    ? allProfiles
    : allProfiles.filter((p) => p.gender?.toLowerCase() === GENDER_MAP[genderFilter].toLowerCase());
  const error = result?.key === searchKey ? result.error : "";
  useContentProtection({ enabled: true });

  useEffect(() => {
    let active = true;
    const query = new URLSearchParams();
    let endpoint;
    if (matrimonyId) {
      query.set("matrimony_id", matrimonyId);
      endpoint = `${API_URL}/registrations/published/by-matrimony-id/?${query.toString()}`;
    } else {
      if (birthStar) query.set("birth_star", birthStar);
      const queryString = query.toString();
      endpoint = `${API_URL}/registrations/published/${queryString ? `?${queryString}` : ""}`;
    }

    fetchWithTokenRefresh(endpoint)
      .then(async (response) => {
        const data = await readApiResponse(response);
        if (!response.ok) {
          throw new Error(data.detail || "Unable to load profiles.");
        }
        if (active) {
          setResult({
            key: searchKey,
            profiles: matrimonyId ? [data] : Array.isArray(data) ? data : data.results || [],
            error: "",
          });
        }
      })
      .catch((requestError) => {
        if (active) {
          setResult({
            key: searchKey,
            profiles: [],
            error: requestError.message || "Unable to load profiles.",
          });
        }
      });

    return () => {
      active = false;
    };
  }, [birthStar, matrimonyId, searchKey]);

  return (
    <div className="profiles-page">
      <div className="profiles-header">
        <h1>{matrimonyId ? "Matrimony ID Search" : "Verified Matrimony Profiles"}</h1>
        <p>{matrimonyId ? `Search result for ${matrimonyId}` : "Browse profiles approved and published by our team."}</p>
      </div>

      {!matrimonyId && (
        <div className="profiles-gender-tabs">
          {GENDER_FILTERS.map((tab) => (
            <button
              key={tab}
              type="button"
              className={`gender-tab${genderFilter === tab ? " active" : ""}`}
              onClick={() => setGenderFilter(tab)}
            >
              {tab}
            </button>
          ))}
        </div>
      )}

      {loading ? <p role="status">Loading published profiles…</p> : null}
      {error ? <p role="alert">{error}</p> : null}
      {!loading && !error && profiles.length === 0 ? (
        <p>{matrimonyId ? "No profile found for this Matrimony ID." : genderFilter === "All" ? "No published profiles are available yet." : `No ${genderFilter.toLowerCase()} profiles are available yet.`}</p>
      ) : null}

      <div className="profiles-grid">
        {profiles.map((profile) => (
          <article
            className={`profile-card${profile.is_highlighted ? " profile-card--highlighted" : ""}`}
            key={profile.id}
          >
            <ProfilePhoto url={profile.profile_photo_url} name={profile.full_name} gender={profile.gender} />
            <div className="profile-content">
            <div className="profile-name-line">
              <h3><span className="diamond-badge-name">{profile.full_name || "Profile"}</span></h3>
            </div>
            {profile.has_premium_badge ? <PremiumBadge /> : null}
              <span className="profile-id">{profile.matrimony_id || "Verified profile"}</span>
              {profile.age ? <p><strong>Age:</strong> {profile.age} years</p> : null}
              {profile.occupation ? <p><strong>Job:</strong> {profile.occupation}</p> : null}
              {profile.state ? <p><strong>State:</strong> {profile.state}</p> : null}
              {profile.birth_star ? <p><strong>Birth Star:</strong> {profile.birth_star}</p> : null}
              <div className="profile-card-actions">
                <Link to={`/profiles/${profile.id}`} className="view-btn">View Profile</Link>
                <ProfileInterestActions
                  profileId={profile.id}
                  className="profile-card-action-controls"
                />
              </div>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}

function ProfilePhoto({ url, name, gender }) {
  const [failed, setFailed] = useState(false);
  if (!url || failed) {
    return <DefaultAvatar className="profile-image profile-image-placeholder" gender={gender} size={120} />;
  }
  return (
    <WatermarkedProfilePhoto className="watermarked-profile-photo--profile-card">
      <img src={url} alt={name} className="profile-image" onError={() => setFailed(true)} />
    </WatermarkedProfilePhoto>
  );
}
