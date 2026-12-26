import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BIRTH_STAR_OPTIONS, CASTE_OPTIONS } from '../constants.js';
import { INDIAN_STATES } from '../data/indianStatesCities.js';
import indianLocationData from '../../registrations/data/indian_locations.json';
import { API_URL, fetchWithTokenRefresh, hasAuthenticatedSession, readApiResponse } from '../api.js';
import commonPageBanner from '../assets/commonpage.webp';
import WatermarkedProfilePhoto from '../components/WatermarkedProfilePhoto';
import DefaultAvatar from '../components/DefaultAvatar';
import './Search.css';

function getDistrictOptions(states) {
  return [...new Set(
    states.flatMap((state) => Object.keys(indianLocationData.locations[state] || {})),
  )];
}

export default function Search() {
  const [filters, setFilters] = useState({
    lookingFor: 'Bride',
    caste: '',
    states: [],
    districts: [],
    heightFrom: '124',
    heightTo: '203',
    ageFrom: '18',
    ageTo: '60',
    birthStars: [],
  });
  const [profiles, setProfiles] = useState([]);
  const [hasSearched, setHasSearched] = useState(false);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [filterErrors, setFilterErrors] = useState({ caste: '', states: '' });
  const navigate = useNavigate();

  const isGuest = !hasAuthenticatedSession();
  const stateOptions = INDIAN_STATES.filter((state) => (
    Object.hasOwn(indianLocationData.locations, state)
  ));
  const districtOptions = getDistrictOptions(filters.states);

  const handleFilterChange = (event) => {
    const { name, value } = event.target;
    setFilters((f) => ({ ...f, [name]: value }));
    if (name === 'caste') {
      setFilterErrors((errors) => ({
        ...errors,
        caste: value ? '' : 'Please select a caste.',
      }));
    }
  };

  const handleMultiSelectChange = (name, values) => {
    if (name === 'states') {
      setFilterErrors((errors) => ({
        ...errors,
        states: values.length ? '' : 'Please select at least one state.',
      }));
      setFilters((current) => {
        const currentDistrictOptions = getDistrictOptions(current.states);
        const hadAllDistrictsSelected = currentDistrictOptions.length > 0
          && currentDistrictOptions.every((district) => current.districts.includes(district));
        const nextDistrictOptions = getDistrictOptions(values);
        const districts = hadAllDistrictsSelected
          ? nextDistrictOptions
          : current.districts.filter((district) => nextDistrictOptions.includes(district));
        return { ...current, states: values, districts };
      });
      return;
    }

    setFilters((current) => ({ ...current, [name]: values }));
  };

  const handleSearch = async (event) => {
    event.preventDefault();
    const nextErrors = {
      caste: filters.caste ? '' : 'Please select a caste.',
      states: filters.states.length ? '' : 'Please select at least one state.',
    };
    setFilterErrors(nextErrors);
    if (nextErrors.caste || nextErrors.states) {
      setHasSearched(false);
      setProfiles([]);
      setSearchError('');
      return;
    }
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
    filters.states.forEach((state) => query.append('state', state));
    const allDistrictsSelected = districtOptions.length > 0
      && districtOptions.every((district) => filters.districts.includes(district));
    if (filters.districts.length > 0 && !allDistrictsSelected) {
      filters.districts.forEach((district) => query.append('district_exact', district));
    }
    filters.birthStars.forEach((birthStar) => query.append('birth_star', birthStar));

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
          <p>Find your perfect partner </p>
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
                <label>Caste <span aria-hidden="true">*</span></label>
                <select
                  name="caste"
                  value={filters.caste}
                  onChange={handleFilterChange}
                  className={filterErrors.caste ? 'is-invalid' : ''}
                  aria-invalid={Boolean(filterErrors.caste)}
                  aria-describedby={filterErrors.caste ? 'search-caste-error' : undefined}
                >
                  <option value="">Select Caste</option>
                  {CASTE_OPTIONS.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                {filterErrors.caste ? <span id="search-caste-error" className="filter-validation-error">{filterErrors.caste}</span> : null}
              </div>
              <MultiSelectDropdown
                id="search-state"
                label="State"
                options={stateOptions}
                selectedValues={filters.states}
                onChange={(values) => handleMultiSelectChange('states', values)}
                placeholder="Select State"
                selectAllLabel="Select All"
                clearLabel="Clear"
                required
                invalid={Boolean(filterErrors.states)}
                errorId="search-state-error"
                errorMessage={filterErrors.states}
              />
            </div>

            <div className="filter-row filter-row--two-columns">
              <MultiSelectDropdown
                id="search-district"
                label="District"
                options={districtOptions}
                selectedValues={filters.districts}
                onChange={(values) => handleMultiSelectChange('districts', values)}
                placeholder={filters.states.length ? 'Select District' : 'Select State First'}
                allOptionLabel="All Districts"
                clearLabel="Clear"
                disabled={!filters.states.length}
              />
              <MultiSelectDropdown
                id="search-birth-star"
                label="Birth Star"
                options={BIRTH_STAR_OPTIONS}
                selectedValues={filters.birthStars}
                onChange={(values) => handleMultiSelectChange('birthStars', values)}
                placeholder="Select Birth Star"
                selectAllLabel="Select All"
                clearLabel="Clear"
              />
            </div>

            <div className="filter-row filter-row--two-columns">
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

function MultiSelectDropdown({
  id,
  label,
  options,
  selectedValues,
  onChange,
  placeholder,
  selectAllLabel,
  allOptionLabel,
  clearLabel,
  disabled = false,
  required = false,
  invalid = false,
  errorId,
  errorMessage,
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [placement, setPlacement] = useState('down');
  const [panelMaxHeight, setPanelMaxHeight] = useState(288);
  const dropdownRef = useRef(null);
  const selected = new Set(selectedValues);
  const allSelected = options.length > 0 && options.every((option) => selected.has(option));
  const summary = allOptionLabel && allSelected
    ? allOptionLabel
    : selectedValues.length > 2
      ? `${selectedValues.slice(0, 2).join(', ')} +${selectedValues.length - 2}`
      : selectedValues.join(', ') || placeholder;

  const updatePlacement = useCallback(() => {
    const anchor = dropdownRef.current?.getBoundingClientRect();
    if (!anchor) return;

    const availableBelow = Math.max(0, window.innerHeight - anchor.bottom - 12);
    const availableAbove = Math.max(0, anchor.top - 12);
    const estimatedHeight = Math.min(
      288,
      16
        + (selectAllLabel || clearLabel ? 43 : 0)
        + (allOptionLabel ? 40 : 0)
        + (options.length * 40),
    );
    const openUp = availableBelow < estimatedHeight && availableAbove > availableBelow;
    const availableInDirection = openUp ? availableAbove : availableBelow;

    setPlacement(openUp ? 'up' : 'down');
    setPanelMaxHeight(Math.max(120, Math.min(288, availableInDirection)));
  }, [allOptionLabel, clearLabel, options.length, selectAllLabel]);

  useEffect(() => {
    if (!isOpen) return undefined;

    const reposition = () => updatePlacement();
    window.addEventListener('resize', reposition);
    window.addEventListener('scroll', reposition, true);

    const closeOnOutsideClick = (event) => {
      if (!dropdownRef.current?.contains(event.target)) setIsOpen(false);
    };
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') setIsOpen(false);
    };

    document.addEventListener('click', closeOnOutsideClick);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      window.removeEventListener('resize', reposition);
      window.removeEventListener('scroll', reposition, true);
      document.removeEventListener('click', closeOnOutsideClick);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [isOpen, updatePlacement]);

  const toggleOption = (option) => {
    onChange(
      selected.has(option)
        ? selectedValues.filter((value) => value !== option)
        : [...selectedValues, option],
    );
  };

  const toggleAll = () => onChange(allSelected ? [] : options);

  return (
    <div className="filter-group filter-multi-group">
      <label id={`${id}-label`} htmlFor={`${id}-toggle`}>
        {label} {required ? <span aria-hidden="true">*</span> : null}
      </label>
      <div className={`filter-multi-select${isOpen ? ' is-open' : ''}`} ref={dropdownRef}>
        <button
          id={`${id}-toggle`}
          type="button"
          className={`filter-multi-trigger${invalid ? ' is-invalid' : ''}`}
          aria-labelledby={`${id}-label ${id}-summary`}
          aria-expanded={isOpen}
          aria-controls={`${id}-options`}
          aria-invalid={invalid}
          aria-describedby={invalid ? errorId : undefined}
          disabled={disabled}
          onClick={() => {
            if (!isOpen) updatePlacement();
            setIsOpen((open) => !open);
          }}
        >
          <span
            id={`${id}-summary`}
            className="filter-multi-summary"
            title={allOptionLabel && allSelected ? allOptionLabel : selectedValues.join(', ')}
          >
            {summary}
          </span>
          <span className="filter-multi-chevron" aria-hidden="true">⌄</span>
        </button>
        {isOpen ? (
          <div
            className={`filter-multi-panel filter-multi-panel--${placement}`}
            id={`${id}-options`}
            style={{ maxHeight: `${panelMaxHeight}px` }}
          >
            {selectAllLabel || clearLabel ? (
              <div className="filter-multi-actions">
                {selectAllLabel ? (
                  <button type="button" onClick={toggleAll}>{selectAllLabel}</button>
                ) : null}
                {clearLabel ? (
                  <button type="button" onClick={() => onChange([])}>{clearLabel}</button>
                ) : null}
              </div>
            ) : null}
            {allOptionLabel ? (
              <label className="filter-multi-option filter-multi-all-option">
                <input type="checkbox" checked={allSelected} onChange={toggleAll} />
                <span>{allOptionLabel}</span>
              </label>
            ) : null}
            <div className="filter-multi-options">
              {options.map((option) => (
                <label className="filter-multi-option" key={option}>
                  <input
                    type="checkbox"
                    checked={selected.has(option)}
                    onChange={() => toggleOption(option)}
                  />
                  <span>{option}</span>
                </label>
              ))}
            </div>
            {!options.length ? <p className="filter-multi-empty">No options available.</p> : null}
          </div>
        ) : null}
      </div>
      {invalid && errorMessage ? (
        <span id={errorId} className="filter-validation-error">{errorMessage}</span>
      ) : null}
    </div>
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
          onClick={() => navigate('/login', { state: { returnTo: `/profiles/${profile.id}` } })}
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
        <button
          type="button"
          onClick={() => navigate(
            `/profiles/${profile.id}`,
            { state: { from: "/search", backLabel: "Search" } },
          )}
        >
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
      <DefaultAvatar className="search-result-photo-placeholder guest-photo-placeholder" gender={profile.gender} size={80} />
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
      <DefaultAvatar className="search-result-photo-placeholder" gender={profile.gender} size={80} />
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
