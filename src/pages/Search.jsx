import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BIRTH_STAR_OPTIONS, CASTE_OPTIONS } from '../constants.js';
import { INDIAN_STATES } from '../data/indianStatesCities.js';
import { API_URL, fetchWithTokenRefresh, hasAuthenticatedSession, readApiResponse } from '../api.js';
import commonPageBanner from '../assets/commonpage.png';
import WatermarkedProfilePhoto from '../components/WatermarkedProfilePhoto';
import './Search.css';

export default function Search() {
  const [filters, setFilters] = useState({
    lookingFor: 'Bride',
    caste: '',
    state: '',
    district: '',
    city: '',
    heightFrom: '124',
    heightTo: '203',
    ageFrom: '18',
    ageTo: '60',
    birthStar: '',
  });
  const [profiles, setProfiles] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [districts, setDistricts] = useState([]);
  const [cities, setCities] = useState([]);
  const [locationsLoading, setLocationsLoading] = useState(false);
  const [locationError, setLocationError] = useState('');
  const navigate = useNavigate();

  const isGuest = !hasAuthenticatedSession();

  useEffect(() => {
    if (!filters.state) {
      setDistricts([]);
      setCities([]);
      setLocationError('');
      setLocationsLoading(false);
      return undefined;
    }

    let active = true;
    const controller = new AbortController();
    const query = new URLSearchParams({ state: filters.state });
    if (filters.district) query.set('district', filters.district);

    setLocationError('');
    setLocationsLoading(true);
    fetch(`${API_URL}/registrations/search-locations/?${query}`, {
      signal: controller.signal,
    })
      .then(async (response) => {
        const data = await readApiResponse(response);
        if (!response.ok) {
          throw new Error(data.detail || 'Unable to load locations.');
        }
        return data;
      })
      .then((data) => {
        if (!active) return;
        setDistricts(Array.isArray(data.districts) ? data.districts : []);
        setCities(Array.isArray(data.cities) ? data.cities : []);
      })
      .catch((error) => {
        if (active && error.name !== 'AbortError') {
          setDistricts([]);
          setCities([]);
          setLocationError(error.message || 'Unable to load locations.');
        }
      })
      .finally(() => {
        if (active) setLocationsLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [filters.state, filters.district]);

  const handleFilterChange = (event) => {
    const { name, value } = event.target;
    if (name === 'state') {
      setDistricts([]);
      setCities([]);
      setLocationError('');
      setFilters((current) => ({ ...current, state: value, district: '', city: '' }));
      return;
    }
    if (name === 'district') {
      setCities([]);
      setLocationError('');
      setFilters((current) => ({ ...current, district: value, city: '' }));
      return;
    }
    setFilters((f) => ({ ...f, [name]: value }));
  };

  const handleSearch = async (event) => {
    event.preventDefault();
    setHasSearched(true);
    setSearchError('');
    setProfiles([]);
    setLoading(true);

    const query = new URLSearchParams({
      gender: filters.lookingFor === 'Bride' ? 'Female' : 'Male',
      age_from: filters.ageFrom,
      age_to: filters.ageTo,
      height_from_cm: filters.heightFrom,
      height_to_cm: filters.heightTo,
    });
    if (filters.caste) query.set('caste', filters.caste);
    if (filters.state) query.set('state', filters.state);
    if (filters.district) query.set('district_exact', filters.district);
    if (filters.city) query.set('city', filters.city);
    if (filters.birthStar) query.set('birth_star', filters.birthStar);

    const endpoint = isGuest
      ? `${API_URL}/registrations/guest-search/?${query}`
      : `${API_URL}/registrations/published/?${query}`;

    try {
      const response = isGuest
        ? await fetch(endpoint)
        : await fetchWithTokenRefresh(endpoint);
      const data = await readApiResponse(response);
      if (!response.ok) throw new Error(data.detail || 'Unable to search profiles.');
      const results = Array.isArray(data) ? data : data.results;
      if (!Array.isArray(results)) throw new Error('The profiles response was invalid.');
      setProfiles(results);
    } catch (error) {
      setSearchError(error.message || 'Unable to search profiles.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      {/* Banner */}
      <div className="search-banner">
        <img className="search-banner-image" src={commonPageBanner} alt="" aria-hidden="true" />
        <button className="search-back-btn" onClick={() => navigate(-1)}>&#8592; Back</button>
        <div className="search-banner-content">
          <h1>Search Your Partner Here</h1>
          <p>Find your perfect partner from 5 Lakh+ profiles</p>
        </div>
      </div>

      {/* Filter Section */}
      <div className="search-filter-section">
        <div className="search-filter-card">
          <form onSubmit={handleSearch}>
            <div className="filter-row">
              <div className="filter-group">
                <label>I'm looking for a</label>
                <select name="lookingFor" value={filters.lookingFor} onChange={handleFilterChange}>
                  <option value="Bride">Bride</option>
                  <option value="Groom">Groom</option>
                </select>
              </div>
              <div className="filter-group">
                <label>Caste</label>
                <select name="caste" value={filters.caste} onChange={handleFilterChange}>
                  <option value="">Select Caste</option>
                  {CASTE_OPTIONS.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <div className="filter-group">
                <label htmlFor="search-state">State</label>
                <select id="search-state" name="state" value={filters.state} onChange={handleFilterChange}>
                  <option value="">Select State</option>
                  {INDIAN_STATES.map((state) => <option key={state} value={state}>{state}</option>)}
                </select>
              </div>
            </div>

            <div className="filter-row">
              <div className="filter-group">
                <label htmlFor="search-district">District</label>
                <select
                  id="search-district"
                  name="district"
                  value={filters.district}
                  onChange={handleFilterChange}
                  disabled={!filters.state || locationsLoading || districts.length === 0}
                >
                  <option value="">Select District</option>
                  {districts.map((district) => <option key={district} value={district}>{district}</option>)}
                </select>
              </div>
              <div className="filter-group">
                <label htmlFor="search-city">City</label>
                <select
                  id="search-city"
                  name="city"
                  value={filters.city}
                  onChange={handleFilterChange}
                  disabled={!filters.district || locationsLoading || cities.length === 0}
                >
                  <option value="">Select City</option>
                  {cities.map((city) => <option key={city} value={city}>{city}</option>)}
                </select>
              </div>
              <div className="filter-group">
                <label htmlFor="search-birth-star">Birth Star</label>
                <select id="search-birth-star" name="birthStar" value={filters.birthStar} onChange={handleFilterChange}>
                  <option value="">select</option>
                  {BIRTH_STAR_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
            </div>

            <div className="filter-row">
              <div className="filter-group">
                <label>Height in cm</label>
                <div className="range-row">
                  <select name="heightFrom" value={filters.heightFrom} onChange={handleFilterChange}>
                    {[["124","4'1 (124cm)"],["135","4'5 (135cm)"],["152","5'0 (152cm)"],["165","5'5 (165cm)"],["178","5'10 (178cm)"]].map(([v,l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                  <span>To</span>
                  <select name="heightTo" value={filters.heightTo} onChange={handleFilterChange}>
                    {[["165","5'5 (165cm)"],["178","5'10 (178cm)"],["183","6'0 (183cm)"],["193","6'4 (193cm)"],["203","6'8 (203cm)"]].map(([v,l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                </div>
              </div>
              <div className="filter-group">
                <label>Age Between (Years)</label>
                <div className="range-row">
                  <select name="ageFrom" value={filters.ageFrom} onChange={handleFilterChange}>
                    {Array.from({length:43},(_,i)=>i+18).map(a=><option key={a} value={a}>{a}</option>)}
                  </select>
                  <span>To</span>
                  <select name="ageTo" value={filters.ageTo} onChange={handleFilterChange}>
                    {Array.from({length:43},(_,i)=>i+18).map(a=><option key={a} value={a}>{a}</option>)}
                  </select>
                </div>
              </div>
            </div>

            {locationError && <p className="search-location-error" role="alert">{locationError}</p>}
            <button type="submit" className="search-submit-btn" disabled={loading}>
              Search
            </button>
          </form>
        </div>
      </div>

      {hasSearched && (
        <div className="search-featured-section">
          <h2>Search Results</h2>
          <p className="section-sub">
            {loading
              ? 'Searching profiles…'
              : `${profiles.length} matching profile${profiles.length === 1 ? '' : 's'}`}
          </p>
          {searchError ? <p role="alert">{searchError}</p> : null}
          {!loading && !searchError && profiles.length === 0 ? (
            <p role="status">No profiles match the selected filters.</p>
          ) : null}
          <div className="featured-profiles">
            {profiles.map((profile) =>
              isGuest
                ? <GuestProfileCard key={profile.id} profile={profile} navigate={navigate} />
                : <AuthProfileCard key={profile.id} profile={profile} navigate={navigate} />
            )}
          </div>
        </div>
      )}
    </>
  );
}

/* ── Guest card: blurred photo + limited fields ── */
function GuestProfileCard({ profile, navigate }) {
  return (
    <article className="profile-card">
      <GuestPhoto profile={profile} />
      <div className="profile-info">
        <h4>{profile.full_name}</h4>
        {profile.age ? <span>{profile.age} years</span> : null}
        {profile.education || profile.education_level
          ? <span>{profile.education || profile.education_level}</span>
          : null}
        {profile.birth_star ? <span>⭐ {profile.birth_star}</span> : null}
        <button
          type="button"
          className="guest-view-btn"
          onClick={() => navigate('/registration', { state: { profileId: profile.id } })}
        >
          View Profile
        </button>
      </div>
    </article>
  );
}

/* ── Authenticated card: full info ── */
function AuthProfileCard({ profile, navigate }) {
  return (
    <article className="profile-card">
      <SearchResultPhoto profile={profile} />
      <div className="profile-info">
        <h4>{profile.full_name}</h4>
        <span className="search-result-id">
          Matrimony ID: {profile.matrimony_id || 'Not assigned'}
        </span>
        {profile.age ? <span>{profile.age} years</span> : null}
        {profile.occupation ? <span>{profile.occupation}</span> : null}
        {[profile.city, profile.district, profile.state].filter(Boolean).length ? (
          <span>📍 {[profile.city, profile.district, profile.state].filter(Boolean).join(', ')}</span>
        ) : null}
        {profile.caste ? <span>{profile.caste}</span> : null}
        {profile.birth_star ? <span>{profile.birth_star}</span> : null}
        <button type="button" onClick={() => navigate(`/profiles/${profile.id}`)}>
          View Profile
        </button>
      </div>
    </article>
  );
}

function GuestPhoto({ profile }) {
  const [failed, setFailed] = useState(false);
  if (!profile.blurred_photo_url || failed) {
    return (
      <div className="search-result-photo-placeholder guest-photo-placeholder" aria-label="Profile photo">
        {profile.full_name?.charAt(0)?.toUpperCase() || '?'}
      </div>
    );
  }
  return (
    <WatermarkedProfilePhoto>
      <img
        src={profile.blurred_photo_url}
        alt="Profile"
        className="guest-blurred-photo"
        onError={() => setFailed(true)}
      />
    </WatermarkedProfilePhoto>
  );
}

function SearchResultPhoto({ profile }) {
  const [failed, setFailed] = useState(false);
  if (!profile.profile_photo_url || failed) {
    return (
      <div className="search-result-photo-placeholder" aria-label="No profile photo">
        {profile.full_name?.charAt(0)?.toUpperCase() || '?'}
      </div>
    );
  }
  return (
    <WatermarkedProfilePhoto>
      <img
        src={profile.profile_photo_url}
        alt={profile.full_name || 'Profile'}
        onError={() => setFailed(true)}
      />
    </WatermarkedProfilePhoto>
  );
}
