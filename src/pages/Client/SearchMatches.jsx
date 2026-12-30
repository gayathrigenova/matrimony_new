import { API_URL, fetchWithTokenRefresh } from "../../api.js";
import { BIRTH_STAR_OPTIONS, CASTE_OPTIONS, EDUCATION_LEVEL_OPTIONS } from "../../constants.js";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import ClientLayout from "../../components/ClientLayout";
import ProfileImage from "../../components/ProfileImage";
import PremiumBadge from "../../components/PremiumBadge";
import ProfileInterestActions from "../../components/ProfileInterestActions";
import { sanitizeDigits } from "../../utils/numericInput.js";
import "./SearchMatches.css";


export default function SearchMatches() {
  const navigate = useNavigate();
  const [profiles, setProfiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [searchError, setSearchError] = useState("");

  const [filters, setFilters] = useState({
    gender: "",
    age_from: "",
    age_to: "",
    education: "",
    caste: "",
    birth_star: "",
    marital_status: "",
    district: "",
  });

  const token = localStorage.getItem("access_token");

  const fetchMatches = (queryFilters = filters) => {
    setLoading(true);
    setSearchError("");
    const queryParams = new URLSearchParams();

    Object.entries(queryFilters).forEach(([key, val]) => {
      if (val) queryParams.append(key, val);
    });
    queryParams.set("matching_only", "1");

    const endpoint = `${API_URL}/registrations/published/?${queryParams.toString()}`;

    fetchWithTokenRefresh(endpoint, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
    })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error("Unable to fetch matching profiles.");
        }
        return res.json();
      })
      .then((data) => {
        setProfiles(data.results || data || []);
      })
      .catch((err) => {
        console.error("Fetch matches error:", err);
        setSearchError(err.message || "Unable to fetch matching profiles.");
        setProfiles([]);
      })
      .finally(() => {
        setHasSearched(true);
        setLoading(false);
      });
  };

  const handleFilterChange = (e) => {
    const { name, value } = e.target;
    const nextValue = name === "age_from" || name === "age_to"
      ? sanitizeDigits(value, 2)
      : value;
    setFilters((prev) => ({ ...prev, [name]: nextValue }));
  };

  const handleSearch = (e) => {
    e.preventDefault();
    if (filters.age_from && !/^[0-9]+$/.test(filters.age_from)) {
      setSearchError("Age From must contain digits only.");
      return;
    }
    if (filters.age_to && !/^[0-9]+$/.test(filters.age_to)) {
      setSearchError("Age To must contain digits only.");
      return;
    }
    fetchMatches(filters);
  };

  const handleReset = () => {
    const emptyFilters = {
      gender: "",
      age_from: "",
      age_to: "",
      education: "",
      caste: "",
      birth_star: "",
      marital_status: "",
      district: "",
    };
    setFilters(emptyFilters);
    fetchMatches(emptyFilters);
  };

  return (
    <ClientLayout>
      <div className="search-matches-container">
        <div className="search-matches-header">
          <h1>Search Matches</h1>
          <p>Explore verified published profiles matching your preferences.</p>
        </div>

        {/* SEARCH FILTERS */}
        <div className="filter-card">
          <div className="filter-card-header">
            <h3 className="filter-card-title">🔍 Search Filters</h3>
          </div>
          <form onSubmit={handleSearch}>
            <div className="filter-grid">
              <div className="filter-group">
                <label>Gender</label>
                <select name="gender" value={filters.gender} onChange={handleFilterChange}>
                  <option value="">All Genders</option>
                  <option value="Male">Male</option>
                  <option value="Female">Female</option>
                </select>
              </div>

              <div className="filter-group">
                <label>Age From</label>
                <input
                  type="number"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  min="18"
                  max="70"
                  name="age_from"
                  placeholder="Min Age"
                  value={filters.age_from}
                  onChange={handleFilterChange}
                />
              </div>

              <div className="filter-group">
                <label>Age To</label>
                <input
                  type="number"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  min="18"
                  max="70"
                  name="age_to"
                  placeholder="Max Age"
                  value={filters.age_to}
                  onChange={handleFilterChange}
                />
              </div>

              <div className="filter-group">
                <label>Education Level</label>
                <select
                  name="education"
                  value={filters.education}
                  onChange={handleFilterChange}
                >
                  <option value="">All Education Levels</option>
                  {EDUCATION_LEVEL_OPTIONS.map((level) => (
                    <option key={level} value={level}>{level}</option>
                  ))}
                </select>
              </div>

              <div className="filter-group">
                <label>Caste</label>
                <select
                  name="caste"
                  value={filters.caste}
                  onChange={handleFilterChange}
                >
                  <option value="">All Castes</option>
                  {CASTE_OPTIONS.map((caste) => (
                    <option key={caste} value={caste}>
                      {caste}
                    </option>
                  ))}
                </select>
              </div>

              <div className="filter-group">
                <label htmlFor="search-matches-birth-star">Birth Star</label>
                <select
                  id="search-matches-birth-star"
                  name="birth_star"
                  value={filters.birth_star}
                  onChange={handleFilterChange}
                >
                  <option value="">Any Birth Star</option>
                  {BIRTH_STAR_OPTIONS.map((star) => (
                    <option key={star} value={star}>{star}</option>
                  ))}
                </select>
              </div>

              <div className="filter-group">
                <label>Marital Status</label>
                <select name="marital_status" value={filters.marital_status} onChange={handleFilterChange}>
                  <option value="">All Statuses</option>
                  <option value="Single / Never Married">Single / Never Married</option>
                  <option value="Divorced">Divorced</option>
                  <option value="Widowed">Widowed</option>
                </select>
              </div>

              <div className="filter-group">
                <label>District</label>
                <input
                  type="text"
                  name="district"
                  placeholder="e.g. Ernakulam"
                  value={filters.district}
                  onChange={handleFilterChange}
                />
              </div>
            </div>

            <div className="filter-actions">
              <button type="button" className="btn-reset-filters" onClick={handleReset}>
                Reset Filters
              </button>
              <button type="submit" className="btn-search-filters">
                Search Matches
              </button>
            </div>
          </form>
        </div>

        {loading ? (
          <div className="dashboard-loading" role="status">
            <div className="loading-spinner"></div>
            <p>Searching profiles...</p>
          </div>
        ) : searchError ? (
          <div className="dashboard-error" role="alert">
            <p>{searchError}</p>
          </div>
        ) : hasSearched && profiles.length === 0 ? (
          <div className="empty-results-box">
            <div className="empty-results-icon">👤</div>
            <h3>No Profiles Found</h3>
            <p>Try adjusting your search filters to find profiles.</p>
          </div>
        ) : hasSearched ? (
          <div className="matches-grid">
            {profiles.map((profile) => (
              <div
                key={profile.id}
                className={`profile-card${profile.is_highlighted ? " profile-card--highlighted" : ""}`}
              >
                <div className="profile-card-top">
                  <div className="profile-card-image">
                    <ProfileImage
                      url={profile.profile_photo_url}
                      gender={profile.gender}
                      alt={profile.full_name}
                    />
                  </div>
                  <div className="profile-card-main-info">
                    <h3 className="profile-card-name">
                      <span className="diamond-badge-name">{profile.full_name}</span>
                    </h3>
                    {profile.has_premium_badge ? <PremiumBadge /> : null}
                    <div className="profile-card-id">
                      ID: {profile.matrimony_id || "WN-N/A"}
                    </div>
                    <div className="profile-card-tags">
                      {profile.age && <span className="profile-tag">{profile.age} Yrs</span>}
                      {profile.gender && <span className="profile-tag">{profile.gender}</span>}
                    </div>
                  </div>
                </div>

                <div className="profile-card-details">
                  <div className="card-detail-item">
                    <span>Location</span>
                    <strong>{profile.city || profile.district || "Not Specified"}</strong>
                  </div>
                  <div className="card-detail-item">
                    <span>Education</span>
                    <strong>{profile.education || profile.highest_education || "Not Specified"}</strong>
                  </div>
                  <div className="card-detail-item">
                    <span>Occupation</span>
                    <strong>{profile.occupation || "Not Specified"}</strong>
                  </div>
                  <div className="card-detail-item">
                    <span>Caste</span>
                    <strong>{profile.caste || "Not Specified"}</strong>
                  </div>
                  <div className="card-detail-item">
                    <span>Birth Star</span>
                    <strong>{profile.birth_star || "Not Specified"}</strong>
                  </div>
                </div>

                <div className="profile-card-actions">
                  <button
                    type="button"
                    className="btn-card-action btn-card-view"
                    onClick={() => navigate(
                      `/profiles/${profile.id}`,
                      { state: { from: "/search-matches", backLabel: "Matches" } },
                    )}
                  >
                    View Profile
                  </button>
                  <ProfileInterestActions
                    profileId={profile.id}
                    className="profile-card-action-controls"
                  />
                </div>
              </div>
            ))}
          </div>
        ) : null}

      </div>
    </ClientLayout>
  );
}
