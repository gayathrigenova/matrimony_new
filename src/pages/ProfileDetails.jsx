import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { API_URL, fetchWithTokenRefresh, readApiResponse } from "../api.js";
import PremiumProfileInfo from "../components/PremiumProfileInfo";
import WatermarkedProfilePhoto from "../components/WatermarkedProfilePhoto";
import "./ProfileDetails.css";

export default function ProfileDetails() {
  const { id } = useParams();
  const [profile, setProfile] = useState(null);
  const [error, setError] = useState("");
  const [loadedId, setLoadedId] = useState(null);
  const [photoFailureFor, setPhotoFailureFor] = useState(null);
  const [selectedPhoto, setSelectedPhoto] = useState(null);
  const [galleryOpen, setGalleryOpen] = useState(false);
  const touchStartX = useRef(null);
  const loading = loadedId !== id;
  const photoFailed = photoFailureFor === id;

  const approvedPhotos = useMemo(() => {
    if (!profile) return [];
    const urls = profile.approved_photo_urls || [];
    const ordered = profile.profile_photo_url
      ? [profile.profile_photo_url, ...urls.filter((url) => url !== profile.profile_photo_url)]
      : urls;
    return [...new Set(ordered)].slice(0, 4);
  }, [profile]);
  const primaryPhoto = selectedPhoto && approvedPhotos.includes(selectedPhoto)
    ? selectedPhoto
    : approvedPhotos[0] || profile?.profile_photo_url;
  const currentPhotoIndex = Math.max(0, approvedPhotos.indexOf(primaryPhoto));
  const selectPhoto = (index) => {
    if (approvedPhotos[index]) setSelectedPhoto(approvedPhotos[index]);
  };

  useEffect(() => {
    let active = true;
    fetchWithTokenRefresh(`${API_URL}/registrations/published/${id}/`)
      .then(async (response) => {
        const data = await readApiResponse(response);
        if (!response.ok) throw new Error(data.detail || "Published profile not found.");
        if (active) setProfile(data);
      })
      .catch((requestError) => {
        if (active) setError(requestError.message || "Published profile not found.");
      })
      .finally(() => {
        if (active) setLoadedId(id);
      });

    return () => {
      active = false;
    };
  }, [id]);

  useEffect(() => {
    if (!galleryOpen) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === "Escape") setGalleryOpen(false);
      if (event.key === "ArrowRight") {
        setSelectedPhoto(approvedPhotos[(currentPhotoIndex + 1) % approvedPhotos.length]);
      }
      if (event.key === "ArrowLeft") {
        setSelectedPhoto(approvedPhotos[(currentPhotoIndex - 1 + approvedPhotos.length) % approvedPhotos.length]);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [galleryOpen, approvedPhotos, currentPhotoIndex]);

  if (loading) {
    return (
      <main className="public-profile-page">
        <p className="public-profile-state" role="status">Loading profile…</p>
      </main>
    );
  }

  if (error || !profile) {
    return (
      <main className="public-profile-page">
        <div className="public-profile-state">
          <p className="public-profile-error" role="alert">
            {error || "Published profile not found."}
          </p>
          <Link className="public-profile-back-link" to="/profiles">
            ← Back to Profiles
          </Link>
        </div>
      </main>
    );
  }

  const location = [profile.city, profile.district, profile.state]
    .filter(Boolean)
    .join(", ");
  const summaryDetails = [
    ["Age", profile.age ? `${profile.age} years` : ""],
    ["Gender", profile.gender],
    ["Height", profile.height],
    ["Marital status", profile.marital_status],
    ["Religion", profile.religion],
    ["Caste", profile.caste],
    ["Birth star", profile.birth_star],
    ["Location", location],
    ["Date of birth", profile.date_of_birth],
    [
      "Disability",
      profile.disability && String(profile.disability).toLowerCase() !== "no"
        ? profile.disability
        : "",
    ],
    ["Native place", profile.place],
  ];
  const educationDetails = [
    ["Education level", profile.education_level],
    ["Education", profile.education],
    ["Highest education", profile.highest_education],
    ["Occupation level", profile.occupation_level],
    ["Occupation", profile.occupation],
    ["Company", profile.company],
    ["Income", profile.income],
    ["Work location", profile.work_location || profile.working_place],
  ];
  const familyDetails = [
    ["Father's name", profile.father_name],
    ["Father's occupation", profile.father_occupation],
    ["Mother's name", profile.mother_name],
    ["Mother's occupation", profile.mother_occupation],
    ["Brothers", profile.brothers],
    ["Married brothers", profile.married_brothers],
    ["Sisters", profile.sisters],
    ["Married sisters", profile.married_sisters],
    ["Family financial level", profile.financial_level],
  ];
  return (
    <main className="public-profile-page">
      <div className="public-profile-breadcrumb">
        <Link className="public-profile-back-link" to="/profiles">
          ← Back to Profiles
        </Link>
      </div>
      <div className="public-profile-card">
        <div className={`public-profile-image${approvedPhotos.length > 1 ? " public-profile-image--gallery" : ""}`}>
          {primaryPhoto && !photoFailed ? (
            approvedPhotos.length > 1 ? (
              <>
                <div className="public-profile-gallery-main">
                  <button
                    className="public-profile-main-photo-button"
                    type="button"
                    onClick={() => setGalleryOpen(true)}
                    aria-label={`Open photo gallery. Photo ${currentPhotoIndex + 1} of ${approvedPhotos.length}`}
                  >
                    <WatermarkedProfilePhoto>
                      <img
                        src={primaryPhoto}
                        alt={profile.full_name || "Profile"}
                        onError={() => setPhotoFailureFor(id)}
                      />
                    </WatermarkedProfilePhoto>
                  </button>
                  <button
                    className="public-profile-gallery-arrow public-profile-gallery-arrow--previous"
                    type="button"
                    onClick={() => selectPhoto((currentPhotoIndex - 1 + approvedPhotos.length) % approvedPhotos.length)}
                    aria-label="Previous approved photo"
                  >
                    ‹
                  </button>
                  <button
                    className="public-profile-gallery-arrow public-profile-gallery-arrow--next"
                    type="button"
                    onClick={() => selectPhoto((currentPhotoIndex + 1) % approvedPhotos.length)}
                    aria-label="Next approved photo"
                  >
                    ›
                  </button>
                  <span className="public-profile-gallery-count" aria-live="polite">
                    {currentPhotoIndex + 1} / {approvedPhotos.length}
                  </span>
                </div>
                <div className="public-profile-photo-list" role="group" aria-label="Approved profile photos">
                  {approvedPhotos.map((photo, index) => (
                    <button
                      className={`public-profile-photo-choice${photo === primaryPhoto ? " is-selected" : ""}`}
                      type="button"
                      key={photo}
                      onClick={() => selectPhoto(index)}
                      aria-label={`Show profile photo ${index + 1}`}
                      aria-pressed={photo === primaryPhoto}
                    >
                      <WatermarkedProfilePhoto>
                        <img src={photo} alt="" loading="lazy" />
                      </WatermarkedProfilePhoto>
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <button
                className="public-profile-single-photo-button"
                type="button"
                onClick={() => setGalleryOpen(true)}
                aria-label="Open profile photo preview"
              >
                <WatermarkedProfilePhoto>
                  <img
                    src={primaryPhoto}
                    alt={profile.full_name || "Profile"}
                    onError={() => setPhotoFailureFor(id)}
                  />
                </WatermarkedProfilePhoto>
              </button>
            )
          ) : (
            <div className="public-profile-image-fallback" aria-label="No profile photo">
              {profile.full_name?.charAt(0)?.toUpperCase() || "?"}
            </div>
          )}
        </div>
        <div className="public-profile-info">
          {profile.matrimony_id ? (
            <span className="public-profile-id">{profile.matrimony_id}</span>
          ) : null}
          <h1>{profile.full_name || "Profile"}</h1>
          <ProfileDetailGrid details={summaryDetails} />
        </div>
      </div>
      <div className="public-profile-sections">
        <PremiumProfileInfo profileId={profile.id} />
        {educationDetails.some(([, value]) => hasProfileValue(value)) ? (
          <ProfileSection title="Education & Career" details={educationDetails} />
        ) : null}
        {familyDetails.some(([, value]) => hasProfileValue(value)) || hasProfileValue(profile.about_family) ? (
          <section className="public-profile-section-card">
            <h2>Family Details</h2>
            <ProfileDetailGrid details={familyDetails}>
              {hasProfileValue(profile.about_family) ? (
                <div className="public-profile-about-family">
                  <h3>About Family</h3>
                  <p className="public-profile-description">{profile.about_family}</p>
                </div>
              ) : null}
            </ProfileDetailGrid>
          </section>
        ) : null}
        {profile.about ? (
          <section className="public-profile-section-card">
            <h2>About</h2>
            <p className="public-profile-description">{profile.about}</p>
          </section>
        ) : null}
      </div>
      {galleryOpen && primaryPhoto ? (
        <div
          className="public-profile-lightbox-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Profile photo gallery"
          onClick={(event) => {
            if (event.target === event.currentTarget) setGalleryOpen(false);
          }}
          onTouchStart={(event) => {
            touchStartX.current = event.touches[0]?.clientX ?? null;
          }}
          onTouchEnd={(event) => {
            if (touchStartX.current === null) return;
            const swipeDistance = event.changedTouches[0].clientX - touchStartX.current;
            if (Math.abs(swipeDistance) > 40) {
              const direction = swipeDistance < 0 ? 1 : -1;
              selectPhoto((currentPhotoIndex + direction + approvedPhotos.length) % approvedPhotos.length);
            }
            touchStartX.current = null;
          }}
        >
          <div className="public-profile-lightbox">
            <button
              className="public-profile-lightbox-close"
              type="button"
              onClick={() => setGalleryOpen(false)}
              aria-label="Close photo gallery"
            >
              ×
            </button>
            <div className="public-profile-lightbox-stage">
              <WatermarkedProfilePhoto className="public-profile-lightbox-image">
                <img src={primaryPhoto} alt={profile.full_name || "Profile"} />
              </WatermarkedProfilePhoto>
              {approvedPhotos.length > 1 ? (
                <>
                  <button
                    className="public-profile-gallery-arrow public-profile-gallery-arrow--previous"
                    type="button"
                    onClick={() => selectPhoto((currentPhotoIndex - 1 + approvedPhotos.length) % approvedPhotos.length)}
                    aria-label="Previous approved photo"
                  >
                    ‹
                  </button>
                  <button
                    className="public-profile-gallery-arrow public-profile-gallery-arrow--next"
                    type="button"
                    onClick={() => selectPhoto((currentPhotoIndex + 1) % approvedPhotos.length)}
                    aria-label="Next approved photo"
                  >
                    ›
                  </button>
                </>
              ) : null}
            </div>
            {approvedPhotos.length > 1 ? (
              <div className="public-profile-lightbox-footer">
                <span className="public-profile-lightbox-count" aria-live="polite">
                  {currentPhotoIndex + 1} / {approvedPhotos.length}
                </span>
                <div className="public-profile-photo-list public-profile-lightbox-thumbnails" role="group" aria-label="Approved profile photos">
                  {approvedPhotos.map((photo, index) => (
                    <button
                      className={`public-profile-photo-choice${photo === primaryPhoto ? " is-selected" : ""}`}
                      type="button"
                      key={photo}
                      onClick={() => selectPhoto(index)}
                      aria-label={`Show profile photo ${index + 1}`}
                      aria-pressed={photo === primaryPhoto}
                    >
                      <WatermarkedProfilePhoto>
                        <img src={photo} alt="" />
                      </WatermarkedProfilePhoto>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </main>
  );
}

function ProfileSection({ title, details }) {
  return (
    <section className="public-profile-section-card">
      <h2>{title}</h2>
      <ProfileDetailGrid details={details} />
    </section>
  );
}

function ProfileDetailGrid({ details, children }) {
  const populatedDetails = details.filter(([, value]) => hasProfileValue(value));
  if (!populatedDetails.length && !children) return null;

  return (
    <div className="public-profile-details">
      {populatedDetails.map(([label, value]) => (
        <div className="public-profile-detail" key={label}>
          <strong>{label}</strong>
          <p>{value}</p>
        </div>
      ))}
      {children}
    </div>
  );
}

function hasProfileValue(value) {
  return value !== null && value !== undefined && String(value).trim() !== "";
}
